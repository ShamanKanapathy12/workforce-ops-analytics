"""
Plant simulator for "Sonoran Fabrication & Assembly" (fictional).

simulate(seed, interventions) returns the plant's raw tables for Jun 1 - Nov 30, 2026.
With interventions=None it produces the baseline dataset used in the main analysis.
The interventions let us test the memo's recommendations as what-if scenarios
(src/run_scenarios.py).

Supported interventions (all optional):
    vacancy_days      {(line, shift): (min_days, max_days)}  faster backfill for a crew
    floats            [{"crew": (line, shift), "n": 2, "days": "all" | "monfri"}]
                      cross-trained float workers who fill gaps on that crew;
                      hours they are not needed are tracked as idle (still paid)
    cert_alerts       True -> renewals happen before expiry (60-day alert), no lapses
    block_uncertified True -> a worker without a valid line cert is not scheduled on the line
    shortage_reduction 0.30 -> kitting/staging prevents 30% of material-shortage events
    quit_multiplier   {(line, shift): 0.7} -> retention actions change quit hazard
"""
import numpy as np
import pandas as pd

START, END = pd.Timestamp("2026-06-01"), pd.Timestamp("2026-11-30")
DAYS = pd.bdate_range(START, END)
SHIFTS = {"Day": "06:30-15:00", "Swing": "15:00-23:30"}

LINES = pd.DataFrame([
    # line,  department,    process,        target crew, std units / labor hr, base defect rate, required cert
    ("FAB-1", "Fabrication", "Welding",        12, 1.50, 0.030, "AWS D1.1 Structural Welding"),
    ("FAB-2", "Fabrication", "CNC Machining",  10, 2.00, 0.022, "CNC Machine Operation"),
    ("ASM-1", "Assembly",    "Final Assembly", 14, 3.00, 0.018, "Torque Tool Certification"),
    ("ASM-2", "Assembly",    "Final Assembly", 14, 2.50, 0.020, "Torque Tool Certification"),
], columns=["line", "department", "process", "target_crew", "std_rate", "base_defect", "required_cert"])

ROLE_BY_PROCESS = {"Welding": "Welder", "CNC Machining": "Machinist", "Final Assembly": "Assembler"}
DOWNTIME_REASONS = ["Material shortage", "Machine breakdown", "Changeover", "Quality hold"]
FLOAT_RATE = 27.0  # cross-trained float workers are paid at experienced-operator rate

# --- Simulation rules (the "ground truth" the analysis should rediscover) ---------------
SIM_RULES = {
    "absence_base": 0.035,          # daily probability a scheduled worker is absent
    "absence_mon_fri": 0.020,       # extra on Mondays and Fridays
    "absence_swing": 0.012,         # extra on swing shift
    "absence_asm2_swing": 0.030,    # extra on ASM-2 swing (problem crew)
    "quit_hazard": 0.0007,          # daily quit probability
    "quit_swing_mult": 1.6,
    "quit_asm2_swing_mult": 3.5,
    "quit_new_hire_mult": 2.2,      # tenure < 90 days
    "vacancy_days": (12, 30),       # days to backfill a vacancy
    "cert_onboarding_days": (3, 24),# new hires work before getting the line cert
    "cert_renewal_lag_days": (0, 40),
    "ot_fatigue_defect": 0.11,      # +11% defect rate per avg OT hour per worker
    "new_hire_defect": 0.45,        # defect multiplier slope on share of new hires
    "uncert_defect": 0.9,           # defect multiplier slope on share of uncertified workers
    "ot_fatigue_efficiency": 0.035, # -3.5% efficiency per avg OT hour per worker
}


def simulate(seed=42, interventions=None):
    iv = interventions or {}
    R = SIM_RULES
    rng = np.random.default_rng(seed)

    worker_rows, cert_rows = [], []
    worker_by_id = {}
    next_id = [1000]

    def new_worker(line, shift, hire_date, seasoned):
        next_id[0] += 1
        wid = f"W{next_id[0]}"
        ln = LINES.loc[LINES.line == line].iloc[0]
        row = dict(
            worker_id=wid, line=line, shift=shift,
            department=ln.department,
            role=ROLE_BY_PROCESS[ln.process],
            hire_date=hire_date.date(),
            hourly_rate=round(float(rng.normal(24 if not seasoned else 27, 2.0)), 2),
            employment_type="Contract" if rng.random() < 0.18 else "Direct",
            termination_date=None,
        )
        worker_rows.append(row)
        worker_by_id[wid] = row
        if seasoned:
            # existing staff: cert issued some time in the past year (12-month validity)
            issued = START - pd.Timedelta(days=int(rng.integers(5, 360)))
            if issued < hire_date:  # cert can't predate the hire
                issued = hire_date + pd.Timedelta(days=int(rng.integers(*R["cert_onboarding_days"])))
        else:
            issued = hire_date + pd.Timedelta(days=int(rng.integers(*R["cert_onboarding_days"])))
        cert_rows.append(dict(worker_id=wid, cert_name=ln.required_cert, issue_date=issued.date(),
                              expiry_date=(issued + pd.DateOffset(years=1)).date()))
        # Lockout/Tagout safety cert for everyone
        loto = max(issued - pd.Timedelta(days=int(rng.integers(0, 30))), hire_date) if seasoned else hire_date
        cert_rows.append(dict(worker_id=wid, cert_name="Lockout/Tagout Safety", issue_date=loto.date(),
                              expiry_date=(loto + pd.DateOffset(years=1)).date()))
        return wid

    # initial roster: full crews, mostly seasoned
    roster, tenure_start = {}, {}
    for _, ln in LINES.iterrows():
        for sh in SHIFTS:
            roster[(ln.line, sh)] = []
            for _ in range(ln.target_crew):
                hire = START - pd.Timedelta(days=int(rng.integers(30, 2500)))
                wid = new_worker(ln.line, sh, hire, seasoned=True)
                roster[(ln.line, sh)].append(wid)
                tenure_start[wid] = hire

    # float workers (intervention): cross-trained, certified on every line
    float_ids = {}  # (line, shift, days) -> list of ids
    for k, f in enumerate(iv.get("floats", [])):
        line, sh = f["crew"]
        ids = []
        for j in range(f["n"]):
            wid = f"F{k + 1}{j + 1:02d}"
            row = dict(worker_id=wid, line=line, shift=sh, department="Float Pool", role="Float (cross-trained)",
                       hire_date=(START - pd.Timedelta(days=1500)).date(), hourly_rate=FLOAT_RATE,
                       employment_type="Direct", termination_date=None)
            worker_rows.append(row)
            worker_by_id[wid] = row
            tenure_start[wid] = START - pd.Timedelta(days=1500)
            for cert in list(LINES.required_cert.unique()) + ["Lockout/Tagout Safety"]:
                cert_rows.append(dict(worker_id=wid, cert_name=cert, issue_date=(START - pd.Timedelta(days=30)).date(),
                                      expiry_date=(END + pd.Timedelta(days=365)).date(), _renewed=True))
            ids.append(wid)
        float_ids[(line, sh, f.get("days", "all"))] = ids
    float_idle_hours = {}

    pending_hires = []  # (start_date, line, shift)
    attendance_rows, production_rows = [], []

    def cert_valid(wid, cert_name, day, certs_idx):
        for issue, expiry in certs_idx.get((wid, cert_name), []):
            if issue <= day.date() <= expiry:
                return True
        return False

    for day in DAYS:
        # renew expiring certs; baseline renews with a lag, so some lapse
        for c in list(cert_rows):
            if not c.get("_renewed") and pd.Timestamp(c["expiry_date"]) <= day:
                c["_renewed"] = True
                if iv.get("cert_alerts"):
                    new_issue = pd.Timestamp(c["expiry_date"])  # renewed before it lapses
                else:
                    lag = int(rng.integers(*R["cert_renewal_lag_days"]))
                    new_issue = day + pd.Timedelta(days=lag)
                cert_rows.append(dict(worker_id=c["worker_id"], cert_name=c["cert_name"],
                                      issue_date=new_issue.date(),
                                      expiry_date=(new_issue + pd.DateOffset(years=1)).date()))

        # start pending hires
        still_pending = []
        for start_day, ln, sh in pending_hires:
            if start_day <= day:
                wid = new_worker(ln, sh, day, seasoned=False)
                roster[(ln, sh)].append(wid)
                tenure_start[wid] = day
            else:
                still_pending.append((start_day, ln, sh))
        pending_hires = still_pending

        certs_idx = {}
        for c in cert_rows:
            certs_idx.setdefault((c["worker_id"], c["cert_name"]), []).append((c["issue_date"], c["expiry_date"]))

        for _, ln in LINES.iterrows():
            for sh in SHIFTS:
                crew = roster[(ln.line, sh)]
                dow = day.day_of_week
                p_abs = R["absence_base"] + (R["absence_mon_fri"] if dow in (0, 4) else 0)
                if sh == "Swing":
                    p_abs += R["absence_swing"]
                    if ln.line == "ASM-2":
                        p_abs += R["absence_asm2_swing"]

                present = [w for w in crew if rng.random() >= p_abs]
                absent = [w for w in crew if w not in present]
                held = []
                if iv.get("block_uncertified"):
                    held = [w for w in present if not cert_valid(w, ln.required_cert, day, certs_idx)]
                    present = [w for w in present if w not in held]

                # floats fill the gap to target crew before overtime is used
                avail = []
                for (fl, fs, fdays), ids in float_ids.items():
                    if fl == ln.line and fs == sh and (fdays == "all" or dow in (0, 4)):
                        avail += ids
                gap = max(ln.target_crew - len(present), 0)
                used = avail[:gap]
                for w in avail[gap:]:
                    float_idle_hours[(ln.line, sh)] = float_idle_hours.get((ln.line, sh), 0) + 8
                present = present + used
                n_present = max(len(present), 1)

                # overtime covers part of the remaining gap vs target crew (cap 4h per person)
                gap_hours = max(ln.target_crew - len(present), 0) * 8
                covered = gap_hours * rng.uniform(0.55, 0.85)
                base_ot = min(covered / n_present, 4.0)

                ot_by_worker = {}
                for w in present:
                    ot = max(0.0, base_ot + rng.normal(0, 0.6)) if base_ot > 0 else (
                        rng.choice([0, 0, 0, 0, 0, 0, 1, 2]) * 1.0)
                    ot_by_worker[w] = round(min(ot, 4.0) * 2) / 2  # half-hour increments

                for w in crew + used:
                    is_abs = w in absent or w in held
                    attendance_rows.append(dict(
                        date=day.date(), worker_id=w, line=ln.line, shift=sh,
                        scheduled_hours=8.0,
                        regular_hours=0.0 if is_abs else 8.0,
                        overtime_hours=0.0 if is_abs else ot_by_worker[w],
                        absent=int(is_abs),
                        absence_type=("Certification hold" if w in held else
                                      rng.choice(["Sick", "Unplanned", "Unplanned", "PTO"]) if is_abs else None),
                        _cert_ok=cert_valid(w, ln.required_cert, day, certs_idx),
                    ))

                labor_hours = sum(8 + ot_by_worker[w] for w in present)
                avg_ot = np.mean(list(ot_by_worker.values())) if present else 0
                new_share = np.mean([(day - tenure_start[w]).days < 90 for w in present]) if present else 0
                uncert_share = np.mean([not cert_valid(w, ln.required_cert, day, certs_idx) for w in present]) if present else 0

                # downtime
                downtime, reason = 0, None
                if rng.random() < 0.22:
                    reason = rng.choice(DOWNTIME_REASONS, p=[0.38, 0.27, 0.25, 0.10])
                    downtime = int(rng.integers(15, 120))
                    if reason == "Material shortage" and iv.get("shortage_reduction") \
                            and rng.random() < iv["shortage_reduction"]:
                        downtime, reason = 0, None  # prevented by kitting / staging

                productive_hours = labor_hours * (1 - downtime / 510)
                efficiency = (1 - R["ot_fatigue_efficiency"] * avg_ot) * (1 - 0.12 * new_share) * rng.normal(1.0, 0.05)
                produced = max(0, int(productive_hours * ln.std_rate * efficiency))
                planned = int(ln.target_crew * 8 * ln.std_rate)

                defect_rate = ln.base_defect * (1 + R["ot_fatigue_defect"] * avg_ot) \
                    * (1 + R["new_hire_defect"] * new_share) * (1 + R["uncert_defect"] * uncert_share) \
                    * rng.lognormal(0, 0.18)
                defects = int(rng.binomial(produced, min(defect_rate, 0.5))) if produced else 0
                scrap = int(rng.binomial(defects, 0.3)) if defects else 0

                production_rows.append(dict(
                    date=day.date(), line=ln.line, shift=sh,
                    units_planned=planned, units_produced=produced,
                    units_defective=defects, units_scrapped=scrap,
                    downtime_minutes=downtime, downtime_reason=reason,
                ))

                # attrition at end of shift (regular crew only)
                for w in list(crew):
                    hz = R["quit_hazard"]
                    if sh == "Swing":
                        hz *= R["quit_swing_mult"]
                        if ln.line == "ASM-2":
                            hz *= R["quit_asm2_swing_mult"]
                    if (day - tenure_start[w]).days < 90:
                        hz *= R["quit_new_hire_mult"]
                    hz *= iv.get("quit_multiplier", {}).get((ln.line, sh), 1.0)
                    if rng.random() < hz:
                        crew.remove(w)
                        worker_by_id[w]["termination_date"] = day.date()
                        lo_hi = iv.get("vacancy_days", {}).get((ln.line, sh), R["vacancy_days"])
                        lag = int(rng.integers(*lo_hi))
                        pending_hires.append((day + pd.Timedelta(days=lag), ln.line, sh))

    workers = pd.DataFrame(worker_rows)
    certs = pd.DataFrame(cert_rows).drop(columns=["_renewed"], errors="ignore")
    certs = certs[pd.to_datetime(certs.issue_date) <= END].reset_index(drop=True)
    attendance = pd.DataFrame(attendance_rows)
    production = pd.DataFrame(production_rows)
    lines = LINES.drop(columns=["std_rate", "base_defect"]).assign(
        shift_hours=8, std_units_per_labor_hour=LINES.std_rate)
    return dict(workers=workers, certifications=certs, attendance=attendance,
                production=production, lines=lines, float_idle_hours=float_idle_hours)


def write_csvs(sim, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    sim["workers"].to_csv(out_dir / "workers.csv", index=False)
    sim["certifications"].to_csv(out_dir / "certifications.csv", index=False)
    sim["attendance"].drop(columns=["_cert_ok"]).to_csv(out_dir / "attendance.csv", index=False)
    sim["production"].to_csv(out_dir / "production.csv", index=False)
    sim["lines"].to_csv(out_dir / "lines.csv", index=False)
