# Findings Memo: Workforce & Operations Review

**Plant:** Sonoran Fabrication & Assembly (simulated data)
**Period:** June 1 – November 30, 2026 · 131 weekdays · 2 shifts · 4 lines · 117 workers
**Audience:** Plant manager, Fabrication and Assembly operations managers, HR, Quality

---

## Bottom line

One crew, **ASM-2 Swing**, accounts for most of the plant's staffing problems. It produced **21% of all overtime cost** while being one of eight crews. It is also responsible for **10 of the plant's 19 separations**, and it was understaffed on **64% of its shifts**. Separately, **5.9% of worker-shifts were staffed by someone without a valid line certification**. Shifts where that happened had higher defect rates on all four lines.

## Plant at a glance

| Metric | Jun–Nov 2026 |
| --- | --- |
| Units produced | 227,397 |
| Production plan attainment | 94.3% |
| Defect rate | 2.50% |
| Labor cost | $2.90M |
| Overtime cost | $294.5K (overtime hours = 7.6% of regular hours) |
| Absence rate | 5.2% |
| Shifts understaffed (2+ people short) | 20.6% |

## Finding 1: ASM-2 Swing is a staffing hotspot

| | ASM-2 Swing | Other 7 crews (avg) |
| --- | --- | --- |
| Absence rate | 8.5% | 4.7% |
| Overtime as % of regular hours | 12.7% | 6.8% |
| Shifts understaffed | 64% | 7–21% |
| Plan attainment | 88.1% | 93–97% |
| Separations (6 months) | 10 | 1–2 per crew |
| Annualized turnover | 153% | 14–29% |

- The crew's overtime cost was **$63.1K**. If it ran at the other crews' average overtime rate, it would have used about **740 fewer overtime hours, roughly $29K in six months** (about $59K a year).
- **4 of its 10 separations happened within 90 days of hire.** This points to an onboarding and retention problem, not only a scheduling problem.
- Its overtime cost was already the highest in June, then jumped in August and stayed high through November. The likely cycle: each departure leaves a vacancy for several weeks, and the remaining crew covers it with overtime.

## Finding 2: Understaffed shifts miss production plan

- On shifts that were 2+ people short, plan attainment was **86%**, compared with **97%** on fully staffed shifts. Overtime covered only part of the gap.
- Defect rates were about the same on understaffed and fully staffed shifts (2.46% vs. 2.51%). Understaffing hurts output, but in this data it does not show up as a quality problem.

## Finding 3: Certification compliance gap (governance)

| Line | Worker-shifts without valid line cert | Workers affected |
| --- | --- | --- |
| ASM-2 | 8.4% | 24 |
| FAB-1 (structural welding) | 6.6% | 12 |
| ASM-1 | 4.8% | 15 |
| FAB-2 | 3.2% | 6 |

- **82% of these uncertified worker-shifts (586 of 716) came from tenured workers whose certification had lapsed.** The other 18% came from new hires working before they were certified. Most of the problem is renewal tracking, not training capacity.
- Defect rates were higher whenever an uncertified worker was on the shift, on all four lines. The gap was largest on FAB-1 welding: **3.85% vs. 3.32%**.
- A regression controlling for line, overtime and new-hire share confirms the effect (t = 4.3). Each additional 10% of a crew working uncertified adds about **0.28 percentage points** to the defect rate.
- **31 certifications expire between Dec 1, 2026 and Jan 29, 2027** and have not been renewed yet (`outputs/tables/expiring_certs.csv`).

## Finding 4: Smaller patterns worth acting on

- **Absence peaks on Mondays (6.6%) and Fridays (7.1%),** compared with 4.1% midweek.
- **Material shortages caused 42% of downtime** (115 of 275 hours, 101 events). This is the largest single cause, ahead of machine breakdowns.
- **Overtime fatigue has a small, measurable quality cost.** Each extra overtime hour per worker adds about 0.24 points to the defect rate (t = 2.7). The effect is real but modest; line differences explain far more of the variation.

## Recommendations (tested before rollout)

Before recommending anything, I tested each change in the plant simulator. Each change was re-run 40 times and compared with the baseline run on the same random seed. Ranges below are the middle 90% of those runs (`outputs/scenarios/`, chart: `outputs/charts/scenario_impact.png`).

| Change (6-month effect vs. baseline) | Overtime cost | Units produced | Other effects |
| --- | --- | --- | --- |
| **1. ASM-2 Swing: 2 floats + backfill in 5–12 days** | **−$29.0K** (−$17.7K to −$50.0K) | **+3,174** (+1,400 to +5,399) | Understaffed shifts −6.4 pts; floats idle cost $21.8K |
| 1a. Same with 1 float | −$23.6K | +2,058 (range crosses 0) | Idle cost only $6.1K |
| 1b. Same with 3 floats | −$32.4K | +3,483 | Idle cost $44.7K: too many |
| **2. Cert alerts + block uncertified workers** | **+$20.7K** | −1,196 (range crosses 0) | Uncertified work → **0%** (from 5.1% average across runs); defect rate **−0.10 pts** (−0.03 to −0.20) |
| 3. Dedicated Mon/Fri floats on 4 crews | −$13.6K | +1,879 (range crosses 0) | Idle cost $16.5K, more than the overtime saved |
| 4. Kitting review (assumes 30% fewer shortages) | no clear change | +646 (range crosses 0) | Depends on an assumption the data can't confirm |
| Retention actions (assumes 30% fewer quits) | −$6.5K | +655 | Separations −3.3 (range crosses 0) |
| **All of 1 (2 floats) + 2 + 3 + 4** | **−$31.5K** (−$14.5K to −$49.9K) | **+4,691** (+2,334 to +7,120) | Defect rate −0.15 pts, uncertified work 0%, understaffed shifts −6.9 pts |

What the testing changed:

1. **Stabilize ASM-2 Swing with 1–2 cross-trained floats and faster backfill.** This cuts about $24–29K of overtime and adds 2,000–3,000 units over six months.
   - **It does not lower total labor cost.** The floats work hours that used to go unfilled, so the payoff is more output and fewer understaffed shifts, not cheaper labor.
   - Labor cost per good unit stays flat (±$0.06, within noise). A third float is wasted: its idle time costs more than the overtime it saves.
   - Run stay and exit interviews in parallel to find out why new hires leave within 90 days.
2. **Automate certification governance, but don't use blocking on its own.** Alerts and blocking bring uncertified work to zero and lower defects.
   - Blocking alone adds about $21K of overtime, because new hires sit out until they are certified.
   - Pair it with the floats from #1, or with certifying new hires during their first week. The combined scenario shows the overtime penalty disappears.
   - The tool is ready: `src/cert_governance.py`. It found **31 certifications to renew by Jan 29** (11 urgent) and **76 assignments in the next two weeks** that would be blocked for 10 workers unless renewed.
3. **Mon/Fri coverage: changed after testing.** Dedicated Mon/Fri floats sat idle too often, because the average gap is about one person.
   - Instead, cover Monday and Friday gaps from the ASM-2 float pool when ASM-2 is fully staffed, or with planned overtime.
   - Focus on the crews with the largest Mon/Fri gaps: ASM-1 Day, FAB-1 Swing, ASM-1 Swing and ASM-2 Day (`absence_gap_mon_fri.csv`).
4. **Kitting review: run it as a process review, not a cost case.** Shortages are spread across all 8 crews (8–16 events each), slightly more on swing shift (58 vs. 43 events), which points to a plant-wide staging issue.
   - Start with FAB-1 Swing and ASM-1 Swing, which have the most shortage hours (17.6 and 17.4).
   - Measure how many shortages the review actually prevents before estimating savings.

## Method and limits

- **Data:** the data is simulated and was generated by `src/generate_data.py` with documented rules. It is not real plant data.
- **Tools:** SQL views and KPI queries in SQLite (`sql/`), and Python (pandas, NumPy) for the regression and charts.
- **Comparisons:** quality comparisons are made within each line, so differences in line mix don't bias the results.
- **Model fit:** the regression explains 18% of shift-level defect variation (R² = 0.18), so treat effect sizes as directional.
- **Scenario limits:** scenario results come from the same simulator that generated the data, so they show how the changes interact under its rules, not a forecast for a real plant. Effects marked "assumes" depend entirely on that assumption.
- **Tests:** `python -m pytest -q` runs 19 checks. They cover the simulator rules, SQL against pandas, the governance tool against SQL, and each intervention.
