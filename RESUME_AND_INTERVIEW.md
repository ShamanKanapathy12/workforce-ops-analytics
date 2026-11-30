# Resume entry and interview prep

## Before you put this on your resume

1. Run both scripts yourself and read every SQL query until you can explain it line by line.
2. Build the Tableau dashboard yourself (TABLEAU_GUIDE.md) and publish it.
3. Push the folder to GitHub.

Interviewers will ask how you calculated things. The questions below are the ones to be ready for.

## Resume entry (Selected Projects)

**Plant Workforce & Operations Analytics** | SQL, Python, Tableau | *Simulated manufacturing data* | 2026
- Built a SQL reporting layer and KPI suite over 6 months of shift-level data for a 4-line fabrication & assembly plant (117 workers, 12,800+ worker-shift records), tracking staffing, overtime, plan attainment, quality and certification compliance.
- Identified one crew driving 21% of plant overtime cost, with 1.8× the absence rate and 153% annualized turnover. Quantified about $29K in excess overtime over 6 months and recommended backfill and float-pool fixes.
- Built a certification-compliance check that found 5.9% of worker-shifts staffed without a valid line certification, 82% of them from lapsed renewals. Those shifts showed higher defect rates on all four lines. Turned the check into a Python tool that flags expiring certifications 60 days ahead and blocks uncertified schedule assignments.
- Tested each recommendation in simulation (40 paired runs) before proposing it. Dropped one that didn't pay off, and showed the combined plan cut overtime by about $31K and added about 4,700 units over 6 months.
- Published an interactive Tableau dashboard with crew scorecards and overtime, staffing and compliance views for operations leadership. *(Add this bullet only after you publish it.)*

Keep "Simulated manufacturing data" in the title line. It's honest, and it's common for portfolio projects.

## Questions you should be able to answer

**"Walk me through this project."**
"I built a reporting layer for a simulated fabrication and assembly plant: about 13,000 attendance records, daily production by line and shift, and worker certifications. In SQL I created a shift-level KPI view covering staffing against target, overtime cost, plan attainment, defect rate and certification status. Then I analyzed it in Python and built a Tableau dashboard. The main finding was that one swing-shift crew was driving 21% of overtime cost because of high absence and turnover. I quantified about $29K in excess overtime and recommended specific fixes."

**"How did you calculate overtime cost?"**
Overtime hours × the worker's hourly rate × 1.5, computed per worker per shift in `v_worker_shift` and then summed.

**"How did you define understaffed?"**
Present headcount below the line's target crew minus one, which means 2 or more people short. One person short is normal and gets absorbed.

**"How did you check certification compliance?"**
For each worker on each day, an `EXISTS` subquery looks for a certification with the line's required cert name whose issue-to-expiry range includes that date. If none exists, the worker was uncertified that day.

**"Why not just average the defect rate column?"**
Because averaging rates gives a small shift the same weight as a big one. I always divide total defects by total units produced.

**"How do you know certification caused the extra defects and not something else?"**
I compared shifts within the same line, and I ran a regression that controls for line, overtime and new-hire share. The uncertified effect stayed significant (t ≈ 4.3). It's still an association, not proof of cause, which is why my recommendation is to fix the governance gap and keep measuring.

**"What would you do with real plant data?"**
Confirm the definitions with the operations managers, such as what counts as understaffed and which certifications are required on each line. Then automate the views as a daily refresh and set up alerts for expiring certifications.

**"How did you test your recommendations?"**
"I turned the data generator into a simulator, switched on each change, and re-ran it 40 times against a baseline using the same random seed. That showed me that dedicated Monday/Friday floats would mostly sit idle, so I dropped that idea. It also showed that blocking uncertified workers on its own creates staffing holes unless it's paired with floats."

**"Why didn't the floats lower total labor cost?"**
"They fill hours that were simply missing before. Overtime only covered part of each gap. So the plant pays for more hours but gets about 3,000 more units. Cost per good unit stays about flat. The case for floats is output and stability, not cost cutting."

**"How do you know your SQL is right?"**
"I wrote 19 pytest checks. They recompute the key SQL numbers independently in pandas, check that the governance tool and the SQL compliance view agree on exactly 716 blocked shifts, and test edge cases like a certification that expires on day 61."

**"Is the data real?"**
"No, it's simulated. I generated it from documented rules so I could check whether my analysis recovered the patterns. For example, I built in higher absence on one crew and checked that my SQL found it."

## How this lines up with the Insight Global Business Analyst role

| What they want | Where it shows up |
| --- | --- |
| Operational analysis and reporting | Shift KPI view, crew scorecard, dashboard |
| Workforce analytics | Absence, overtime, turnover, understaffing analysis |
| Process improvement insights | Recommendations: backfill, float pool, Monday/Friday coverage, material shortages |
| Governance support | Certification compliance check, expiring-cert action list |
| Working with manufacturing leaders | Findings memo written for the plant manager and operations managers |
