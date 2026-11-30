# Plant Workforce & Operations Analytics

End-to-end analytics project for a fabrication & assembly plant: **SQL reporting layer → KPI analysis in Python → Tableau dashboard → recommendations tested in simulation → certification governance tool → automated tests.**

It answers the questions an operations manager asks every week: *Are crews staffed? Where is overtime going? Are we hitting plan? Is quality slipping? Are the people on each line certified to run it?*

> **Data note:** the plant ("Sonoran Fabrication & Assembly") and all of its data are **simulated**. `src/generate_data.py` generates the data from documented rules, so the analysis can be checked against known ground truth.

**Dashboard:** [Tableau Public link, add after publishing](#)
**Findings memo:** [FINDINGS.md](FINDINGS.md)

---

## Key findings (Jun–Nov 2026)

| | |
| --- | --- |
| **One crew drives the overtime problem** | ASM-2 Swing produced 21% of plant overtime cost ($63K) with 1.8× the absence rate, 153% annualized turnover, and understaffing on 64% of its shifts. About $29K of that overtime was excess compared with other crews. |
| **Understaffing costs output** | Shifts 2+ people short reached 86% of production plan, compared with 97% when fully staffed. |
| **Certification compliance gap** | 5.9% of worker-shifts were staffed by someone without a valid line certification. 82% of those came from lapsed renewals, and those shifts had higher defect rates on all 4 lines. |
| **Downtime** | Material shortages caused 42% of downtime hours. |

![Overtime cost by crew](outputs/charts/overtime_cost_by_crew.png)
![Defects by certification status](outputs/charts/defects_by_cert_status.png)

## Recommendations, tested before rollout

Each recommendation was re-run in the plant simulator 40 times against a paired baseline (`src/run_scenarios.py`):

| Change | Overtime (6 mo) | Units | Verdict |
| --- | --- | --- | --- |
| ASM-2 Swing: 2 floats + faster backfill | −$29K | +3,174 | Do it. The gain is output; total labor cost does not fall |
| Cert alerts + block uncertified | +$21K alone | −1,196 | Do it, but pair it with floats, or blocking creates staffing holes |
| Dedicated Mon/Fri floats | −$14K | +1,879 | Dropped: idle cost ($16.5K) exceeds the overtime saved |
| All combined | −$31.5K | +4,691 | Defects −0.15 pts, uncertified work 0% |

![Scenario impact](outputs/charts/scenario_impact.png)

## Certification governance tool

`python src/cert_governance.py --as-of 2026-11-30 --days 60`
- **Expiry alerts:** found 31 certifications due by Jan 29 (11 urgent), with a priority for each.
- **Schedule validator:** blocks any planned assignment where the worker won't hold the line's required certification. For the next two weeks it flagged 76 assignments for 10 workers. Run on the past data, it would have blocked 716 worker-shifts, which matches the SQL compliance check exactly.

## What's in the repo

```
├── src/
│   ├── plant_sim.py          # plant simulator; baseline + what-if interventions
│   ├── generate_data.py      # writes the baseline dataset (seed 42)
│   ├── run_analysis.py       # loads SQLite, runs SQL, regression, charts, findings.json
│   ├── cert_governance.py    # expiry alerts + schedule validator (Recommendation 2)
│   └── run_scenarios.py      # tests all recommendations across 40 paired runs
├── sql/
│   ├── 01_build_views.sql    # reporting layer: v_worker_shift, v_shift_kpis
│   └── 02_kpi_queries.sql    # 14 KPI queries (scorecard, turnover, compliance, shortages, ...)
├── tests/test_project.py     # 19 automated checks (pytest)
├── data/raw/                 # workers, attendance, production, certifications, lines
├── outputs/
│   ├── tables/               # one CSV per KPI query + regression results
│   ├── governance/           # expiry alerts, 2-week schedule check, historical block check
│   ├── scenarios/            # scenario summary, per-run results
│   ├── tableau/              # flat extracts for the dashboard
│   ├── charts/               # PNG charts
│   └── findings.json         # headline numbers used in the memo
├── FINDINGS.md               # memo for plant leadership
├── TABLEAU_GUIDE.md          # how the dashboard was built
└── RESUME_AND_INTERVIEW.md   # resume entry + interview prep
```

## Data model

| Table | Grain | Rows |
| --- | --- | --- |
| `lines` | production line | 4 |
| `workers` | worker (incl. hires and separations) | 117 |
| `certifications` | certification issued to a worker | 321 |
| `attendance` | worker × day | 12,875 |
| `production` | line × shift × day | 1,048 |

Two SQL views form the reporting layer:
- **`v_worker_shift`** adds pay, overtime cost (1.5×), tenure, and a **certification-validity check** to each attendance record. The check is a date-range join against `certifications`.
- **`v_shift_kpis`** is one row per line × shift × day. It holds headcount vs. target, understaffing flag, labor hours, overtime, labor cost, plan attainment, units per labor hour, defect rate, and labor cost per good unit.

## KPIs tracked

Absence rate · understaffed-shift % · overtime hours, cost and % of regular hours · production plan attainment · units per labor hour vs. standard · defect and scrap rate · labor cost per good unit · annualized turnover and early (<90-day) separations · certification compliance and expiring certifications · downtime by reason.

## Method notes

- Rates are always built as ratios of sums, never as averages of row-level rates.
- Quality comparisons are made within each line, so differences in line mix don't bias the results.
- An OLS regression of shift defect rate on overtime per worker, new-hire share and uncertified share, with line fixed effects, separates these drivers (R² = 0.18).
- The SQL is written in SQLite but uses standard SQL, so it ports to Snowflake or Postgres with minor changes.

## Run it

```bash
pip install -r requirements.txt
python src/generate_data.py      # -> data/raw/*.csv
python src/run_analysis.py       # -> data/plant_ops.db, outputs/tables, charts, tableau
python src/cert_governance.py    # -> outputs/governance/
python src/run_scenarios.py      # -> outputs/scenarios/ (about 2 minutes)
python -m pytest -q              # 19 checks
```

**Tools:** SQL (SQLite), Python (pandas, NumPy, Matplotlib, pytest), Tableau Public
