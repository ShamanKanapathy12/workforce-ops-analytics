-- =====================================================================
-- Sonoran Fabrication & Assembly (simulated) - reporting layer
-- Builds reusable views on top of the raw tables. Run once after load.
-- Dialect: SQLite (standard SQL; ports to Snowflake/Postgres with minor changes)
-- =====================================================================

-- 1. One row per worker per shift, enriched with pay and certification status
DROP VIEW IF EXISTS v_worker_shift;
CREATE VIEW v_worker_shift AS
SELECT
    a.date,
    a.worker_id,
    a.line,
    a.shift,
    l.department,
    a.absent,
    a.absence_type,
    a.regular_hours,
    a.overtime_hours,
    w.hourly_rate,
    w.employment_type,
    a.regular_hours * w.hourly_rate                 AS regular_cost,
    a.overtime_hours * w.hourly_rate * 1.5          AS overtime_cost,
    julianday(a.date) - julianday(w.hire_date)      AS tenure_days,
    CASE WHEN julianday(a.date) - julianday(w.hire_date) < 90 THEN 1 ELSE 0 END AS is_new_hire,
    -- governance check: does the worker hold a valid line certification on this date?
    CASE WHEN EXISTS (
        SELECT 1 FROM certifications c
        WHERE c.worker_id = a.worker_id
          AND c.cert_name = l.required_cert
          AND a.date BETWEEN c.issue_date AND c.expiry_date
    ) THEN 1 ELSE 0 END                              AS has_valid_cert
FROM attendance a
JOIN workers w ON w.worker_id = a.worker_id
JOIN lines   l ON l.line      = a.line;

-- 2. One row per line per shift per day: the core operations KPI table
DROP VIEW IF EXISTS v_shift_kpis;
CREATE VIEW v_shift_kpis AS
WITH crew AS (
    SELECT
        date, line, shift,
        COUNT(*)                                            AS rostered,
        SUM(1 - absent)                                     AS present,
        SUM(absent)                                         AS absent,
        SUM(regular_hours + overtime_hours)                 AS labor_hours,
        SUM(overtime_hours)                                 AS overtime_hours,
        SUM(regular_cost + overtime_cost)                   AS labor_cost,
        SUM(overtime_cost)                                  AS overtime_cost,
        AVG(CASE WHEN absent = 0 THEN overtime_hours END)   AS avg_ot_per_worker,
        AVG(CASE WHEN absent = 0 THEN is_new_hire END)      AS new_hire_share,
        SUM(CASE WHEN absent = 0 AND has_valid_cert = 0 THEN 1 ELSE 0 END) AS uncertified_present
    FROM v_worker_shift
    GROUP BY date, line, shift
)
SELECT
    p.date,
    CAST(strftime('%m', p.date) AS INTEGER)                 AS month_num,
    CASE strftime('%w', p.date)
        WHEN '1' THEN 'Mon' WHEN '2' THEN 'Tue' WHEN '3' THEN 'Wed'
        WHEN '4' THEN 'Thu' WHEN '5' THEN 'Fri' END         AS weekday,
    p.line,
    l.department,
    p.shift,
    l.target_crew,
    c.rostered,
    c.present,
    c.absent,
    l.target_crew - c.present                               AS headcount_gap,
    CASE WHEN c.present < l.target_crew - 1 THEN 1 ELSE 0 END AS is_understaffed,
    c.labor_hours,
    c.overtime_hours,
    c.avg_ot_per_worker,
    c.new_hire_share,
    c.uncertified_present,
    c.labor_cost,
    c.overtime_cost,
    p.units_planned,
    p.units_produced,
    p.units_defective,
    p.units_scrapped,
    p.downtime_minutes,
    p.downtime_reason,
    1.0 * p.units_produced  / p.units_planned               AS plan_attainment,
    1.0 * p.units_produced  / c.labor_hours                 AS units_per_labor_hour,
    l.std_units_per_labor_hour,
    1.0 * p.units_defective / NULLIF(p.units_produced, 0)   AS defect_rate,
    c.labor_cost / NULLIF(p.units_produced - p.units_scrapped, 0) AS labor_cost_per_good_unit
FROM production p
JOIN crew  c ON c.date = p.date AND c.line = p.line AND c.shift = p.shift
JOIN lines l ON l.line = p.line;
