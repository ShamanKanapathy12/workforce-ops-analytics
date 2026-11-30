"""
Certification governance tool (Recommendation 2).

  1. Expiry alerts: active workers whose line or safety certification expires within
     the next N days (default 60) and has not been renewed yet.
  2. Schedule validator: checks every planned assignment (date, worker, line) and
     BLOCKS any worker who will not hold the line's required certification that day.

Usage:
    python src/cert_governance.py                    # as of 2026-11-30, 60-day window
    python src/cert_governance.py --as-of 2026-10-01 --days 30

Outputs (outputs/governance/):
    cert_expiry_alerts.csv          action list for HR / training
    schedule_check_next_2_weeks.csv validator run on the next two weeks' planned roster
    historical_block_check.csv      what the validator would have blocked Jun-Nov
"""
from pathlib import Path
import argparse
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RAW, OUT = ROOT / "data" / "raw", ROOT / "outputs" / "governance"


def load():
    workers = pd.read_csv(RAW / "workers.csv", parse_dates=["hire_date", "termination_date"])
    certs = pd.read_csv(RAW / "certifications.csv", parse_dates=["issue_date", "expiry_date"])
    lines = pd.read_csv(RAW / "lines.csv")
    return workers, certs, lines


def expiry_alerts(workers, certs, as_of, days=60):
    """Latest certification per worker x cert that expires in (as_of, as_of + days] and is not renewed."""
    as_of = pd.Timestamp(as_of)
    active = workers[(workers.hire_date <= as_of) &
                     (workers.termination_date.isna() | (workers.termination_date > as_of))]
    latest = (certs.sort_values("expiry_date")
                   .groupby(["worker_id", "cert_name"], as_index=False).last())
    due = latest[(latest.expiry_date > as_of) & (latest.expiry_date <= as_of + pd.Timedelta(days=days))]
    due = due.merge(active[["worker_id", "line", "shift", "role"]], on="worker_id")
    due["days_until_expiry"] = (due.expiry_date - as_of).dt.days
    due["priority"] = pd.cut(due.days_until_expiry, [-1, 14, 30, days],
                             labels=["Urgent (<=14 days)", "Soon (15-30 days)", f"Upcoming (31-{days} days)"])
    return due.sort_values("expiry_date")[
        ["worker_id", "line", "shift", "role", "cert_name", "expiry_date", "days_until_expiry", "priority"]]


def validate_schedule(schedule, certs, lines):
    """schedule: DataFrame with date, worker_id, line. Adds has_valid_cert and status (OK / BLOCKED)."""
    s = schedule.copy()
    s["date"] = pd.to_datetime(s["date"])
    s = s.merge(lines[["line", "required_cert"]], on="line", how="left")
    m = s.reset_index().merge(certs, left_on=["worker_id", "required_cert"],
                              right_on=["worker_id", "cert_name"], how="left")
    m["valid"] = (m.issue_date <= m.date) & (m.date <= m.expiry_date)
    valid = m.groupby("index").valid.any()
    s["has_valid_cert"] = valid.reindex(s.index, fill_value=False).astype(bool)
    s["status"] = s.has_valid_cert.map({True: "OK", False: "BLOCKED: no valid " + "line certification"})
    return s


def planned_roster(workers, start, end):
    """Next period's planned schedule: every active worker on their home line/shift each weekday."""
    days = pd.bdate_range(start, end)
    active = workers[workers.termination_date.isna() & (workers.hire_date <= pd.Timestamp(start))]
    return active[["worker_id", "line", "shift"]].merge(pd.DataFrame({"date": days}), how="cross")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--as-of", default="2026-11-30")
    ap.add_argument("--days", type=int, default=60)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    workers, certs, lines = load()

    alerts = expiry_alerts(workers, certs, a.as_of, a.days)
    alerts.to_csv(OUT / "cert_expiry_alerts.csv", index=False)
    print(f"Expiry alerts as of {a.as_of} (next {a.days} days): {len(alerts)}")
    print(alerts.priority.value_counts().sort_index().to_string(), "\n")

    start = pd.Timestamp(a.as_of) + pd.Timedelta(days=1)
    plan = planned_roster(workers, start, start + pd.Timedelta(days=13))
    checked = validate_schedule(plan, certs, lines)
    checked.to_csv(OUT / "schedule_check_next_2_weeks.csv", index=False)
    blocked = checked[checked.status != "OK"]
    print(f"Next 2 weeks: {len(checked)} planned assignments, {len(blocked)} blocked "
          f"({blocked.worker_id.nunique()} workers)")

    att = pd.read_csv(RAW / "attendance.csv")
    hist = validate_schedule(att[att.absent == 0][["date", "worker_id", "line", "shift"]], certs, lines)
    summary = (hist.assign(blocked=hist.status != "OK")
                   .groupby("line").agg(assignments=("blocked", "size"), would_block=("blocked", "sum"))
                   .assign(block_rate=lambda d: (d.would_block / d.assignments).round(4)).reset_index())
    summary.to_csv(OUT / "historical_block_check.csv", index=False)
    print(f"Jun-Nov check: validator would have blocked {int(summary.would_block.sum())} "
          f"of {int(summary.assignments.sum())} worker-shifts")


if __name__ == "__main__":
    main()
