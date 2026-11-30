"""
Test suite: run with  `python -m pytest -q`  from the project root.

Checks that
  - the simulator is reproducible and its data obeys basic business rules,
  - the SQL reporting layer agrees with an independent pandas calculation,
  - the certification governance tool agrees with the SQL compliance check,
  - each recommendation's intervention does what it claims in the simulator.
"""
import sqlite3
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from plant_sim import simulate, LINES  # noqa: E402
import cert_governance as cg  # noqa: E402
from run_scenarios import kpis, SCENARIOS  # noqa: E402

RAW = ROOT / "data" / "raw"


@pytest.fixture(scope="session", autouse=True)
def build_pipeline():
    """Regenerate data and rebuild the database so tests run on fresh outputs."""
    for script in ("generate_data.py", "run_analysis.py"):
        subprocess.run([sys.executable, str(ROOT / "src" / script)], check=True, cwd=ROOT,
                       stdout=subprocess.DEVNULL)


@pytest.fixture(scope="session")
def con():
    c = sqlite3.connect(ROOT / "data" / "plant_ops.db")
    yield c
    c.close()


@pytest.fixture(scope="session")
def baseline():
    return simulate(42)


@pytest.fixture(scope="session")
def raw():
    return {n: pd.read_csv(RAW / f"{n}.csv") for n in ("workers", "certifications", "attendance", "production", "lines")}


# ---------------------------------------------------------------- simulator
def test_simulator_is_reproducible(baseline):
    again = simulate(42)
    for name in ("workers", "certifications", "attendance", "production"):
        pd.testing.assert_frame_equal(baseline[name], again[name])


def test_csvs_match_seed_42(raw, baseline):
    assert len(raw["attendance"]) == len(baseline["attendance"])
    assert raw["production"].units_produced.sum() == baseline["production"].units_produced.sum()


def test_attendance_business_rules(raw):
    a = raw["attendance"]
    assert (a.loc[a.absent == 1, ["regular_hours", "overtime_hours"]] == 0).all().all()
    assert a.overtime_hours.between(0, 4).all()
    assert ((a.overtime_hours * 2) % 1 == 0).all(), "overtime is logged in half-hour steps"
    assert not a.duplicated(["date", "worker_id"]).any(), "one shift per worker per day"


def test_production_business_rules(raw):
    p = raw["production"]
    assert (p.units_defective <= p.units_produced).all()
    assert (p.units_scrapped <= p.units_defective).all()
    assert len(p) == 131 * 4 * 2, "131 weekdays x 4 lines x 2 shifts"


def test_no_certificate_before_hire(raw):
    m = raw["certifications"].merge(raw["workers"][["worker_id", "hire_date"]], on="worker_id")
    assert (m.issue_date >= m.hire_date).all()


def test_workers_only_on_home_crew(raw):
    m = raw["attendance"].merge(raw["workers"][["worker_id", "line", "shift"]], on="worker_id",
                                suffixes=("", "_home"))
    assert (m.line == m.line_home).all() and (m["shift"] == m.shift_home).all()


# ---------------------------------------------------------------- SQL vs pandas
def test_sql_overtime_cost_matches_pandas(con, raw):
    sql = pd.read_sql_query("SELECT SUM(overtime_cost) v FROM v_shift_kpis", con).v.item()
    a = raw["attendance"].merge(raw["workers"][["worker_id", "hourly_rate"]], on="worker_id")
    assert sql == pytest.approx((a.overtime_hours * a.hourly_rate * 1.5).sum(), rel=1e-9)


def test_sql_rates_match_pandas(con, raw):
    s = pd.read_csv(ROOT / "outputs" / "tables" / "plant_summary.csv").iloc[0]
    p, a = raw["production"], raw["attendance"]
    assert s.plan_attainment == pytest.approx(p.units_produced.sum() / p.units_planned.sum(), abs=1e-4)
    assert s.defect_rate == pytest.approx(p.units_defective.sum() / p.units_produced.sum(), abs=1e-4)
    assert s.absence_rate == pytest.approx(a.absent.mean(), abs=1e-4)


def test_one_kpi_row_per_crew_day(con):
    n, d = pd.read_sql_query(
        "SELECT COUNT(*) n, COUNT(DISTINCT date || line || shift) d FROM v_shift_kpis", con).iloc[0]
    assert n == d == 1048


def test_scenario_kpis_use_same_definitions_as_sql(con, baseline):
    k = kpis(baseline)
    sql = pd.read_sql_query("SELECT SUM(overtime_cost) ot, SUM(units_produced) u FROM v_shift_kpis", con).iloc[0]
    assert k["overtime_cost"] == pytest.approx(sql.ot, rel=1e-9)
    assert k["units_produced"] == sql.u


# ---------------------------------------------------------------- governance tool
def test_validator_agrees_with_sql_compliance_check(con, raw):
    sql_uncert = pd.read_sql_query(
        "SELECT COUNT(*) n FROM v_worker_shift WHERE absent = 0 AND has_valid_cert = 0", con).n.item()
    w, c, l = cg.load()
    a = raw["attendance"]
    checked = cg.validate_schedule(a[a.absent == 0][["date", "worker_id", "line"]], c, l)
    assert (checked.status != "OK").sum() == sql_uncert


def test_expiry_alerts_agree_with_sql(con):
    w, c, _ = cg.load()
    alerts = cg.expiry_alerts(w, c, "2026-11-30", 60)
    sql = pd.read_csv(ROOT / "outputs" / "tables" / "expiring_certs.csv")
    assert set(zip(alerts.worker_id, alerts.cert_name)) == set(zip(sql.worker_id, sql.cert_name))


def test_validator_edge_cases():
    lines = pd.DataFrame({"line": ["FAB-1"], "required_cert": ["Weld"]})
    certs = pd.DataFrame({
        "worker_id": ["A", "B", "C", "D"],
        "cert_name": ["Weld", "Weld", "Weld", "Forklift"],
        "issue_date": pd.to_datetime(["2026-01-01", "2025-01-01", "2026-12-15", "2026-01-01"]),
        "expiry_date": pd.to_datetime(["2027-01-01", "2026-01-01", "2027-12-15", "2027-01-01"]),
    })
    sched = pd.DataFrame({"date": ["2026-12-01"] * 5, "worker_id": ["A", "B", "C", "D", "E"],
                          "line": ["FAB-1"] * 5})
    out = cg.validate_schedule(sched, certs, lines).set_index("worker_id").status
    assert out["A"] == "OK"                    # valid cert
    assert out["B"].startswith("BLOCKED")      # expired
    assert out["C"].startswith("BLOCKED")      # not issued yet
    assert out["D"].startswith("BLOCKED")      # wrong certification
    assert out["E"].startswith("BLOCKED")      # no certification at all


def test_alert_on_expiry_boundary():
    workers = pd.DataFrame({"worker_id": ["A", "B"], "line": "FAB-1", "shift": "Day", "role": "Welder",
                            "hire_date": pd.to_datetime(["2020-01-01"] * 2), "termination_date": pd.NaT})
    certs = pd.DataFrame({"worker_id": ["A", "B"], "cert_name": "Weld",
                          "issue_date": pd.to_datetime(["2025-12-30", "2026-01-31"]),
                          "expiry_date": pd.to_datetime(["2026-12-30", "2027-01-31"])})
    alerts = cg.expiry_alerts(workers, certs, "2026-12-01", 60)
    assert list(alerts.worker_id) == ["A"]     # B expires on day 61 -> not yet


# ---------------------------------------------------------------- interventions
def test_cert_governance_removes_uncertified_work():
    sim = simulate(42, SCENARIOS["R2: Cert alerts + block uncertified"])
    pres = sim["attendance"][sim["attendance"].absent == 0]
    assert pres._cert_ok.all()


def test_floats_only_work_their_assigned_crew_and_fill_gaps():
    sim = simulate(42, SCENARIOS["R1: ASM-2 Swing, 2 floats + fast backfill"])
    a = sim["attendance"]
    f = a[a.worker_id.str.startswith("F")]
    assert len(f) > 0
    assert (f.line == "ASM-2").all() and (f["shift"] == "Swing").all() and (f.absent == 0).all()
    # floats never push a crew above target
    present = a[a.absent == 0].groupby(["date", "line", "shift"]).worker_id.apply(
        lambda s: s.str.startswith("F").any()).rename("has_float").reset_index()
    counts = a[a.absent == 0].groupby(["date", "line", "shift"]).size().rename("n").reset_index()
    m = present.merge(counts)
    assert (m.loc[m.has_float, "n"] <= 14).all()


def test_monday_friday_floats_only_on_monday_friday():
    sim = simulate(7, SCENARIOS["R3: Mon/Fri floats (4 crews)"])
    f = sim["attendance"][sim["attendance"].worker_id.str.startswith("F")]
    assert set(pd.to_datetime(f.date).dt.day_of_week) <= {0, 4}


def test_full_kitting_removes_all_shortages():
    sim = simulate(42, {"shortage_reduction": 1.0})
    assert (sim["production"].downtime_reason != "Material shortage").all()


def test_scenario_outputs_exist():
    summary = ROOT / "outputs" / "scenarios" / "scenario_summary.csv"
    assert summary.exists(), "run `python src/run_scenarios.py` first"
    s = pd.read_csv(summary)
    assert set(SCENARIOS) == set(s.scenario)
