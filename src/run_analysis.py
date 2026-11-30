"""
End-to-end analysis:
  1. Load raw CSVs into a SQLite database (data/plant_ops.db)
  2. Build the reporting views (sql/01_build_views.sql)
  3. Run every KPI query (sql/02_kpi_queries.sql) -> outputs/tables/*.csv
  4. Export flat tables for Tableau -> outputs/tableau/*.csv
  5. Fit a regression of defect rate on staffing drivers
  6. Save charts -> outputs/charts/*.png and headline numbers -> outputs/findings.json

Usage:  python src/run_analysis.py
"""
from pathlib import Path
import json
import re
import sqlite3

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parent.parent
RAW, SQL, OUT = ROOT / "data" / "raw", ROOT / "sql", ROOT / "outputs"
for sub in ("tables", "tableau", "charts"):
    (OUT / sub).mkdir(parents=True, exist_ok=True)

# ---------------------------------------------------------------- 1. load
db_path = ROOT / "data" / "plant_ops.db"
db_path.unlink(missing_ok=True)
con = sqlite3.connect(db_path)
for name in ("lines", "workers", "certifications", "attendance", "production"):
    df = pd.read_csv(RAW / f"{name}.csv")
    df.to_sql(name, con, index=False)
con.execute("CREATE INDEX ix_att ON attendance(date, line, shift)")
con.execute("CREATE INDEX ix_cert ON certifications(worker_id, cert_name)")

# ---------------------------------------------------------------- 2. views
con.executescript((SQL / "01_build_views.sql").read_text())

# ---------------------------------------------------------------- 3. KPI queries
text = (SQL / "02_kpi_queries.sql").read_text()
blocks = re.split(r"^-- name: (\w+)\s*$", text, flags=re.M)[1:]
results = {}
for name, query in zip(blocks[0::2], blocks[1::2]):
    results[name] = pd.read_sql_query(query, con)
    results[name].to_csv(OUT / "tables" / f"{name}.csv", index=False)
    print(f"{name:28s} {len(results[name]):>4} rows")

# ---------------------------------------------------------------- 4. Tableau extracts
shift_kpis = pd.read_sql_query("SELECT * FROM v_shift_kpis", con)
shift_kpis["crew"] = shift_kpis.line + " " + shift_kpis["shift"]
shift_kpis.to_csv(OUT / "tableau" / "shift_kpis.csv", index=False)
pd.read_sql_query("SELECT * FROM v_worker_shift", con).to_csv(OUT / "tableau" / "worker_shifts.csv", index=False)
results["crew_scorecard"].assign(crew=lambda d: d.line + " " + d["shift"]).to_csv(
    OUT / "tableau" / "crew_scorecard.csv", index=False)
results["attrition_by_crew"].to_csv(OUT / "tableau" / "attrition_by_crew.csv", index=False)

# ---------------------------------------------------------------- 5. regression
d = shift_kpis.dropna(subset=["defect_rate"]).copy()
d["uncert_share"] = d.uncertified_present / d.present
X = pd.concat([
    d[["avg_ot_per_worker", "new_hire_share", "uncert_share"]],
    pd.get_dummies(d.line, prefix="line", drop_first=True, dtype=float),
], axis=1)
X.insert(0, "intercept", 1.0)
y = d.defect_rate.values
beta, *_ = np.linalg.lstsq(X.values, y, rcond=None)
resid = y - X.values @ beta
n, k = X.shape
sigma2 = resid @ resid / (n - k)
se = np.sqrt(np.diag(sigma2 * np.linalg.inv(X.values.T @ X.values)))
reg = pd.DataFrame({"term": X.columns, "coef": beta, "std_err": se, "t_stat": beta / se})
r2 = 1 - (resid @ resid) / ((y - y.mean()) @ (y - y.mean()))
reg.to_csv(OUT / "tables" / "defect_regression.csv", index=False)
print(f"\nDefect-rate regression (n={n}, R^2={r2:.3f})\n", reg.round(4).to_string(index=False))

# ---------------------------------------------------------------- 6. charts
plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
HILITE, BASE = "#C0392B", "#7F8C8D"
sc = results["crew_scorecard"].assign(crew=lambda x: x.line + " " + x["shift"])
problem = sc.sort_values("ot_pct_of_regular").crew.iloc[-1]

fig, ax = plt.subplots(figsize=(7, 3.6))
s = sc.sort_values("overtime_cost")
ax.barh(s.crew, s.overtime_cost / 1000, color=[HILITE if c == problem else BASE for c in s.crew])
ax.set_xlabel("Overtime cost, Jun-Nov 2026 ($ thousands)")
ax.set_title("Overtime cost by crew")
fig.tight_layout(); fig.savefig(OUT / "charts" / "overtime_cost_by_crew.png", dpi=160); plt.close(fig)

fig, ax = plt.subplots(figsize=(7, 3.6))
s = sc.sort_values("absence_rate")
ax.barh(s.crew, s.absence_rate * 100, color=[HILITE if c == problem else BASE for c in s.crew])
ax.set_xlabel("Absence rate (%)")
ax.set_title("Absence rate by crew")
fig.tight_layout(); fig.savefig(OUT / "charts" / "absence_by_crew.png", dpi=160); plt.close(fig)

cq = results["cert_compliance_quality"]
fig, ax = plt.subplots(figsize=(7, 3.6))
pv = cq.pivot(index="line", columns="crew_status", values="defect_rate") * 100
pv[["Fully certified crew", "Uncertified worker present"]].plot(kind="bar", ax=ax, color=["#AEB6BF", HILITE], rot=0)
ax.set_ylabel("Defect rate (%)")
ax.set_xlabel("")
ax.set_title("Shifts with an uncertified worker have more defects on every line")
ax.legend(frameon=False)
fig.tight_layout(); fig.savefig(OUT / "charts" / "defects_by_cert_status.png", dpi=160); plt.close(fig)

si = results["staffing_impact"]
fig, ax = plt.subplots(figsize=(5, 3.4))
labels = si.is_understaffed.map({0: "Fully staffed\n(at most 1 short)", 1: "Understaffed\n(2+ short)"})
ax.bar(labels, si.plan_attainment * 100, color=["#AEB6BF", HILITE], width=0.55)
for x, v in zip(labels, si.plan_attainment * 100):
    ax.text(x, v + 1, f"{v:.0f}%", ha="center")
ax.set_ylim(0, 110)
ax.set_ylabel("Production plan attainment (%)")
ax.set_title("Understaffed shifts miss plan")
fig.tight_layout(); fig.savefig(OUT / "charts" / "plan_attainment_by_staffing.png", dpi=160); plt.close(fig)

mt = results["monthly_trend"]
fig, ax = plt.subplots(figsize=(7, 3.6))
months = {6: "Jun", 7: "Jul", 8: "Aug", 9: "Sep", 10: "Oct", 11: "Nov"}
for (ln, sh), g in mt.groupby(["line", "shift"]):
    crew = f"{ln} {sh}"
    ax.plot(g.month_num.map(months), g.overtime_cost / 1000,
            color=HILITE if crew == problem else "#D5D8DC", lw=2.5 if crew == problem else 1.2,
            label=crew if crew == problem else None)
ax.set_ylabel("Overtime cost ($ thousands)")
ax.set_title(f"Monthly overtime cost: {problem} vs other crews")
ax.legend(frameon=False)
fig.tight_layout(); fig.savefig(OUT / "charts" / "monthly_overtime_trend.png", dpi=160); plt.close(fig)

# ---------------------------------------------------------------- findings
ps = results["plant_summary"].iloc[0]
others = sc[sc.crew != problem]
p_row = sc[sc.crew == problem].iloc[0]
# savings if the problem crew ran at the other crews' average OT % of regular hours
reg_hours_problem = shift_kpis[shift_kpis.crew == problem].eval("labor_hours - overtime_hours").sum()
avg_rate = (shift_kpis[shift_kpis.crew == problem].overtime_cost.sum()
            / shift_kpis[shift_kpis.crew == problem].overtime_hours.sum())
excess_ot_hours = (p_row.ot_pct_of_regular - others.ot_pct_of_regular.mean()) * reg_hours_problem
staffing = results["staffing_impact"].set_index("is_understaffed")
cc = results["cert_compliance"]
ccq = results["cert_compliance_quality"]
fab1 = ccq[ccq.line == "FAB-1"].set_index("crew_status").defect_rate
att = results["attrition_by_crew"]
wk = results["absence_by_weekday"].set_index("weekday").absence_rate
coef = reg.set_index("term")

findings = {
    "period": "2026-06-01 to 2026-11-30 (131 weekdays, 2 shifts, 4 lines)",
    "plant": {k: (float(v) if hasattr(v, "item") else v) for k, v in ps.items()},
    "problem_crew": problem,
    "problem_crew_absence_rate": float(p_row.absence_rate),
    "other_crews_absence_rate_avg": float(others.absence_rate.mean()),
    "problem_crew_ot_pct": float(p_row.ot_pct_of_regular),
    "other_crews_ot_pct_avg": float(others.ot_pct_of_regular.mean()),
    "problem_crew_ot_cost": float(p_row.overtime_cost),
    "problem_crew_share_of_plant_ot_cost": float(p_row.overtime_cost / sc.overtime_cost.sum()),
    "excess_ot_hours_6mo": float(excess_ot_hours),
    "excess_ot_cost_6mo": float(excess_ot_hours * avg_rate),
    "problem_crew_separations": int(att.set_index(att.line + " " + att["shift"]).loc[problem, "separations"]),
    "problem_crew_annualized_turnover": float(att.set_index(att.line + " " + att["shift"]).loc[problem, "annualized_turnover"]),
    "plant_separations": int(att.separations.sum()),
    "understaffed_share": float(ps.share_shifts_understaffed),
    "understaffed_plan_attainment": float(staffing.loc[1, "plan_attainment"]),
    "staffed_plan_attainment": float(staffing.loc[0, "plan_attainment"]),
    "understaffed_defect_rate": float(staffing.loc[1, "defect_rate"]),
    "staffed_defect_rate": float(staffing.loc[0, "defect_rate"]),
    "understaffed_cost_per_good_unit": float(staffing.loc[1, "labor_cost_per_good_unit"]),
    "staffed_cost_per_good_unit": float(staffing.loc[0, "labor_cost_per_good_unit"]),
    "regression_r2": float(r2),
    "defect_rate_per_ot_hour": float(coef.loc["avg_ot_per_worker", "coef"]),
    "defect_rate_per_ot_hour_t": float(coef.loc["avg_ot_per_worker", "t_stat"]),
    "defect_rate_new_hire_coef": float(coef.loc["new_hire_share", "coef"]),
    "defect_rate_uncert_coef": float(coef.loc["uncert_share", "coef"]),
    "defect_rate_uncert_t": float(coef.loc["uncert_share", "t_stat"]),
    "cert_compliance": cc.to_dict(orient="records"),
    "fab1_defect_uncertified": float(fab1.get("Uncertified worker present", np.nan)),
    "fab1_defect_certified": float(fab1.get("Fully certified crew", np.nan)),
    "cert_quality_by_line": ccq.to_dict(orient="records"),
    "plant_uncertified_share": float(cc.uncertified_worker_shifts.sum() / cc.worker_shifts.sum()),
    "problem_crew_understaffed_share": float(p_row.share_shifts_understaffed),
    "problem_crew_plan_attainment": float(p_row.plan_attainment),
    "problem_crew_early_separations": int(att.set_index(att.line + " " + att["shift"]).loc[problem, "separations_under_90_days"]),
    "expiring_certs_next_60d": int(len(results["expiring_certs"])),
    "absence_mon": float(wk["Mon"]), "absence_fri": float(wk["Fri"]),
    "absence_midweek": float(wk[["Tue", "Wed", "Thu"]].mean()),
    "top_downtime_reason": results["downtime_by_reason"].iloc[0].to_dict(),
}
(OUT / "findings.json").write_text(json.dumps(findings, indent=2, default=float))
print("\nfindings.json written")
con.close()
