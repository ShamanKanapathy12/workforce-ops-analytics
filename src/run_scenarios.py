"""
What-if test of the memo's four recommendations.

Each scenario re-runs the plant simulator with an intervention switched on, across
many random seeds, and compares it with the baseline run on the SAME seed (paired
comparison), so the difference comes from the intervention, not from luck.

Scenarios
  R1  ASM-2 Swing stabilization: backfill in 5-12 days (vs 12-30) + N cross-trained floats (N = 1, 2, 3)
  R2  Certification governance: 60-day renewal alerts + block uncertified workers from the line
  R3  Monday/Friday coverage: 1 float on Mon/Fri for the four crews with the largest Mon/Fri gaps
  R4  Kitting / staging review: ASSUMES 30% of material-shortage events are prevented
  RX  Retention actions on ASM-2 Swing: ASSUMES quit rate falls 30% (shown separately)
  ALL R1 (2 floats) + R2 + R3 + R4

Usage:  python src/run_scenarios.py [--seeds 20]
Outputs: outputs/scenarios/*.csv, outputs/charts/scenario_impact.png
"""
from pathlib import Path
import argparse
from multiprocessing import Pool

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from plant_sim import simulate, LINES, FLOAT_RATE

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs" / "scenarios"
CHARTS = ROOT / "outputs" / "charts"

FAST_BACKFILL = {("ASM-2", "Swing"): (5, 12)}
MONFRI_CREWS = [("ASM-1", "Day"), ("FAB-1", "Swing"), ("ASM-1", "Swing"), ("ASM-2", "Day")]


def r1(n):
    return {"vacancy_days": FAST_BACKFILL, "floats": [{"crew": ("ASM-2", "Swing"), "n": n, "days": "all"}]}


R2 = {"cert_alerts": True, "block_uncertified": True}
R3 = {"floats": [{"crew": c, "n": 1, "days": "monfri"} for c in MONFRI_CREWS]}
R4 = {"shortage_reduction": 0.30}
RX = {"quit_multiplier": {("ASM-2", "Swing"): 0.70}}

SCENARIOS = {
    "Baseline": {},
    "R1: ASM-2 Swing, 1 float + fast backfill": r1(1),
    "R1: ASM-2 Swing, 2 floats + fast backfill": r1(2),
    "R1: ASM-2 Swing, 3 floats + fast backfill": r1(3),
    "R2: Cert alerts + block uncertified": R2,
    "R3: Mon/Fri floats (4 crews)": R3,
    "R4: Kitting review (assumed -30% shortages)": R4,
    "RX: Retention (assumed -30% quits, ASM-2 Swing)": RX,
    "ALL: R1 (2 floats) + R2 + R3 + R4": {**r1(2), **R2, **R4,
                                         "floats": r1(2)["floats"] + R3["floats"]},
}


def kpis(sim):
    """Same definitions as the SQL reporting layer (sql/01_build_views.sql)."""
    w = sim["workers"]
    att = sim["attendance"].merge(w[["worker_id", "hourly_rate"]], on="worker_id")
    pres = att[att.absent == 0]
    p = sim["production"]
    target = LINES.set_index("line").target_crew

    ot_cost = (pres.overtime_hours * pres.hourly_rate * 1.5).sum()
    reg_cost = (pres.regular_hours * pres.hourly_rate).sum()
    idle_cost = sum(sim["float_idle_hours"].values()) * FLOAT_RATE
    total = reg_cost + ot_cost + idle_cost
    good = (p.units_produced - p.units_scrapped).sum()

    crew_present = pres.groupby(["date", "line", "shift"]).size().rename("present").reset_index()
    crew_present["understaffed"] = crew_present.present < crew_present.line.map(target) - 1
    a2 = pres[(pres.line == "ASM-2") & (pres["shift"] == "Swing")]
    regular_rows = att[~att.worker_id.str.startswith("F")]
    real_absence = regular_rows.absent.astype(bool) & (regular_rows.absence_type != "Certification hold")

    return {
        "overtime_hours": pres.overtime_hours.sum(),
        "overtime_cost": ot_cost,
        "float_idle_cost": idle_cost,
        "total_labor_cost": total,
        "units_produced": p.units_produced.sum(),
        "plan_attainment": p.units_produced.sum() / p.units_planned.sum(),
        "defect_rate": p.units_defective.sum() / p.units_produced.sum(),
        "labor_cost_per_good_unit": total / good,
        "uncertified_share": 1 - pres._cert_ok.mean(),
        "understaffed_share": crew_present.understaffed.mean(),
        "absence_rate": real_absence.mean(),
        "asm2_swing_overtime_cost": (a2.overtime_hours * a2.hourly_rate * 1.5).sum(),
        "separations": w[~w.worker_id.str.startswith("F")].termination_date.notna().sum(),
        "shortage_downtime_hours": p.loc[p.downtime_reason == "Material shortage", "downtime_minutes"].sum() / 60,
    }


def run_one(args):
    name, seed = args
    return {"scenario": name, "seed": seed, **kpis(simulate(seed, SCENARIOS[name]))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=20)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    jobs = [(name, s) for s in range(1, a.seeds + 1) for name in SCENARIOS]
    with Pool() as pool:
        rows = pool.map(run_one, jobs)
    res = pd.DataFrame(rows)
    res.to_csv(OUT / "scenario_runs_by_seed.csv", index=False)

    metrics = [c for c in res.columns if c not in ("scenario", "seed")]
    base = res[res.scenario == "Baseline"].set_index("seed")[metrics]
    out = []
    for name in SCENARIOS:
        sc = res[res.scenario == name].set_index("seed")[metrics]
        delta = sc - base
        row = {"scenario": name}
        for m in metrics:
            row[m] = sc[m].mean()
            row[f"{m}_delta"] = delta[m].mean()
            row[f"{m}_delta_p05"] = delta[m].quantile(0.05)
            row[f"{m}_delta_p95"] = delta[m].quantile(0.95)
        out.append(row)
    summary = pd.DataFrame(out)
    summary.to_csv(OUT / "scenario_summary.csv", index=False)

    # compact, readable table
    show = pd.DataFrame({
        "Scenario": summary.scenario,
        "Overtime cost": summary.overtime_cost.round(0),
        "Δ overtime cost": summary.overtime_cost_delta.round(0),
        "Float idle cost": summary.float_idle_cost.round(0),
        "Δ total labor cost": summary.total_labor_cost_delta.round(0),
        "Δ units produced": summary.units_produced_delta.round(0),
        "Plan attainment": (summary.plan_attainment * 100).round(1),
        "Defect rate %": (summary.defect_rate * 100).round(2),
        "Uncertified share %": (summary.uncertified_share * 100).round(1),
        "Understaffed shifts %": (summary.understaffed_share * 100).round(1),
        "Labor $ / good unit": summary.labor_cost_per_good_unit.round(2),
        "ASM-2 Swing OT cost": summary.asm2_swing_overtime_cost.round(0),
        "Separations": summary.separations.round(1),
    })
    show.to_csv(OUT / "scenario_table.csv", index=False)
    pd.set_option("display.width", 250)
    print(show.to_string(index=False))

    # chart: two panels - change in overtime cost and in units produced, 90% interval across seeds
    s = summary[summary.scenario != "Baseline"].iloc[::-1]
    y = np.arange(len(s))
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6), sharey=True)
    for ax, m, scale, label, good_if_neg in [
        (axes[0], "overtime_cost", 1000, "Change in overtime cost ($K, 6 months)", True),
        (axes[1], "units_produced", 1, "Change in units produced (6 months)", False),
    ]:
        mean = s[f"{m}_delta"] / scale
        lo, hi = s[f"{m}_delta_p05"] / scale, s[f"{m}_delta_p95"] / scale
        good = (mean < 0) if good_if_neg else (mean > 0)
        ax.barh(y, mean, xerr=[mean - lo, hi - mean], capsize=3,
                color=["#1E8449" if g else "#C0392B" for g in good])
        ax.axvline(0, color="black", lw=0.8)
        ax.set_xlabel(label)
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    axes[0].set_yticks(y, s.scenario)
    fig.suptitle(f"Recommendation impact vs baseline, {a.seeds} paired simulation runs "
                 "(bar = mean, whiskers = middle 90% of runs)", fontsize=10)
    fig.tight_layout()
    fig.savefig(CHARTS / "scenario_impact.png", dpi=160)
    plt.close(fig)


if __name__ == "__main__":
    main()
