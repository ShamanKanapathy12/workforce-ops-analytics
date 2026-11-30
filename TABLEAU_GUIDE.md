# Build the Dashboard in Tableau Public (about 2–3 hours)

You will build a one-page **Plant Workforce & Operations Dashboard** with KPI tiles, five charts and filters, then publish it so you have a public link for your resume and LinkedIn.

## 0. Set up (10 min)

1. Download **Tableau Public** (free, works on Mac): public.tableau.com, then "Create" and "Download Tableau Public". Make a free account.
2. Open Tableau Public. Under **Connect**, choose **Text file** and pick `outputs/tableau/shift_kpis.csv`.
   - This is your main table: one row per line, shift and day, 1,048 rows.
3. Check the data types at the top of each column. `Date` should be a date, `Line`, `Shift`, `Crew` and `Weekday` should be text, and everything else should be a number.
4. Click **Sheet 1** at the bottom.

> **Important rule for ratios:** never average a rate column such as `Defect Rate`. Build every rate from sums with a calculated field, as shown below. Averaging rates gives small shifts the same weight as big ones, and interviewers like to ask about this.

## 1. Create calculated fields (15 min)

Use **Analysis > Create Calculated Field** to create each of these:

| Name | Formula |
| --- | --- |
| Defect Rate % | `SUM([Units Defective]) / SUM([Units Produced])` |
| Plan Attainment % | `SUM([Units Produced]) / SUM([Units Planned])` |
| Absence Rate % | `SUM([Absent]) / SUM([Rostered])` |
| OT % of Regular Hours | `SUM([Overtime Hours]) / (SUM([Labor Hours]) - SUM([Overtime Hours]))` |
| Units per Labor Hour | `SUM([Units Produced]) / SUM([Labor Hours])` |
| Understaffed Shift % | `AVG([Is Understaffed])` |
| Cert Status | `IF [Uncertified Present] > 0 THEN "Uncertified worker present" ELSE "Fully certified crew" END` |
| Staffing Status | `IF [Is Understaffed] = 1 THEN "Understaffed (2+ short)" ELSE "Fully staffed" END` |

Format the % fields as percentages: right-click the field, then **Default Properties > Number Format > Percentage**.

## 2. Build the sheets (about 1 hour)

Rename each sheet by double-clicking its tab.

**Sheet "KPI – Overtime Cost"**
- Drag `Overtime Cost` to **Text** on the Marks card. Format it as currency with 0 decimals.
- Repeat on new sheets for: `Units Produced`, `Plan Attainment %`, `Defect Rate %`, `Absence Rate %`.
- These become the KPI tiles across the top of the dashboard.

**Sheet "Overtime Cost by Crew"** (bar chart)
- `Crew` on Rows, `SUM(Overtime Cost)` on Columns. Sort descending.
- Highlight the problem crew: create a field `Is ASM-2 Swing` = `[Crew] = "ASM-2 Swing"` and drag it to **Color**. Use red for True and grey for False.

**Sheet "Monthly Overtime Trend"** (line chart)
- `Date` on Columns: right-click it and pick **Month** (the continuous option).
- `SUM(Overtime Cost)` on Rows, and `Crew` on **Color**.
- Use the same red/grey highlight field so ASM-2 Swing stands out.

**Sheet "Crew Scorecard"** (table)
- `Crew` on Rows.
- Drag `Measure Names` to Columns and `Measure Values` to Text.
- Keep only these measures: Absence Rate %, OT % of Regular Hours, Understaffed Shift %, Plan Attainment %, Defect Rate %, Units per Labor Hour.
- Optional: drag `Measure Values` to Color to make it a heat map.

**Sheet "Staffing vs Plan"** (bar chart)
- `Staffing Status` on Columns, `Plan Attainment %` on Rows. Add data labels (the "T" icon in the toolbar).

**Sheet "Certification vs Defects"** (grouped bar chart)
- `Line` and then `Cert Status` on Columns, `Defect Rate %` on Rows, and `Cert Status` on Color.

## 3. Assemble the dashboard (30 min)

1. Click **New Dashboard** (the grid icon at the bottom). Set **Size** to Fixed, 1400 × 900.
2. Drag in a **Horizontal** container across the top and put the 5 KPI sheets in it.
3. Below it, place a 2 × 2 grid:
   - Overtime Cost by Crew | Monthly Overtime Trend
   - Staffing vs Plan | Certification vs Defects
4. Put the Crew Scorecard along the bottom.
5. Add a **Text** object at the top with the title *"Plant Workforce & Operations Dashboard, Jun–Nov 2026 (simulated data)"*.
6. Add filters: on the Overtime by Crew sheet, click the funnel icon to **Use as Filter**. Also add `Line`, `Shift` and `Date (Month)` filters and apply them to all sheets: right-click the filter, then **Apply to Worksheets > All Using This Data Source**.

## 4. Optional second page: Certification compliance (20 min)

- Connect a second data source: **Data > New Data Source** and pick `outputs/tableau/worker_shifts.csv`.
- Make the field `Uncertified Share` = `SUM(IF [Absent]=0 AND [Has Valid Cert]=0 THEN 1 ELSE 0 END) / SUM(IF [Absent]=0 THEN 1 ELSE 0 END)`.
- Build a bar chart of it by `Line`, and a table of `outputs/tables/expiring_certs.csv` as a "renewals due" action list.

## 5. Publish (5 min)

1. Go to **File > Save to Tableau Public As…** and name it `Plant Workforce & Operations Dashboard`.
2. Copy the public link. Then:
   - Add it to the README (replace the placeholder link).
   - Add it to your resume project line and to your LinkedIn **Featured** section.
3. Take a screenshot of the dashboard, save it as `outputs/charts/dashboard.png`, and put it in the README.

## Check your numbers

With no filters applied, your dashboard should match these numbers from `outputs/findings.json`:

| Check | Expected |
| --- | --- |
| Total overtime cost | $294,539 |
| Plan attainment | 94.3% |
| Defect rate | 2.50% |
| ASM-2 Swing overtime cost | $63,122 |
| Plan attainment, understaffed shifts | 86% |

If a number is off, the usual cause is an averaged rate (see the rule in step 0).
