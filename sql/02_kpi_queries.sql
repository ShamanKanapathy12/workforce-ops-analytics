-- =====================================================================
-- KPI queries. Each block starts with "-- name: <query_name>".
-- src/run_analysis.py runs every block and saves the result to
-- outputs/tables/<query_name>.csv
-- =====================================================================

-- name: plant_summary
-- Headline numbers for the whole period
SELECT
    COUNT(*)                                                  AS shifts,
    SUM(units_produced)                                       AS units_produced,
    ROUND(1.0 * SUM(units_produced) / SUM(units_planned), 4)  AS plan_attainment,
    ROUND(1.0 * SUM(units_defective) / SUM(units_produced), 4) AS defect_rate,
    ROUND(SUM(labor_hours), 1)                                AS labor_hours,
    ROUND(SUM(overtime_hours), 1)                             AS overtime_hours,
    ROUND(SUM(overtime_hours) / SUM(labor_hours - overtime_hours), 4) AS ot_pct_of_regular,
    ROUND(SUM(labor_cost), 0)                                 AS labor_cost,
    ROUND(SUM(overtime_cost), 0)                              AS overtime_cost,
    ROUND(1.0 * SUM(absent) / SUM(rostered), 4)               AS absence_rate,
    ROUND(AVG(is_understaffed), 4)                            AS share_shifts_understaffed
FROM v_shift_kpis;

-- name: crew_scorecard
-- One row per line x shift (8 crews): the main table for operations leadership
SELECT
    line, shift, department, target_crew,
    ROUND(AVG(present), 1)                                    AS avg_present,
    ROUND(1.0 * SUM(absent) / SUM(rostered), 4)               AS absence_rate,
    ROUND(AVG(is_understaffed), 4)                            AS share_shifts_understaffed,
    ROUND(SUM(overtime_hours), 1)                             AS overtime_hours,
    ROUND(SUM(overtime_cost), 0)                              AS overtime_cost,
    ROUND(SUM(overtime_hours) / SUM(labor_hours - overtime_hours), 4) AS ot_pct_of_regular,
    ROUND(1.0 * SUM(units_produced) / SUM(units_planned), 4)  AS plan_attainment,
    ROUND(SUM(units_produced) / SUM(labor_hours), 3)          AS units_per_labor_hour,
    MAX(std_units_per_labor_hour)                             AS std_units_per_labor_hour,
    ROUND(1.0 * SUM(units_defective) / SUM(units_produced), 4) AS defect_rate,
    ROUND(SUM(labor_cost) / SUM(units_produced - units_scrapped), 2) AS labor_cost_per_good_unit
FROM v_shift_kpis
GROUP BY line, shift, department, target_crew
ORDER BY line, shift;

-- name: monthly_trend
SELECT
    month_num, line, shift,
    ROUND(1.0 * SUM(absent) / SUM(rostered), 4)               AS absence_rate,
    ROUND(SUM(overtime_hours), 1)                             AS overtime_hours,
    ROUND(SUM(overtime_cost), 0)                              AS overtime_cost,
    ROUND(1.0 * SUM(units_produced) / SUM(units_planned), 4)  AS plan_attainment,
    ROUND(1.0 * SUM(units_defective) / SUM(units_produced), 4) AS defect_rate
FROM v_shift_kpis
GROUP BY month_num, line, shift
ORDER BY month_num, line, shift;

-- name: absence_by_weekday
SELECT
    weekday,
    ROUND(1.0 * SUM(absent) / SUM(rostered), 4)               AS absence_rate,
    ROUND(AVG(overtime_hours), 1)                             AS avg_overtime_hours_per_shift
FROM v_shift_kpis
GROUP BY weekday
ORDER BY CASE weekday WHEN 'Mon' THEN 1 WHEN 'Tue' THEN 2 WHEN 'Wed' THEN 3
                      WHEN 'Thu' THEN 4 ELSE 5 END;

-- name: defects_by_overtime_band
-- Quality vs fatigue: compare each line against itself so line mix doesn't bias the result
SELECT
    line,
    CASE WHEN avg_ot_per_worker < 0.5 THEN '1. <0.5 h'
         WHEN avg_ot_per_worker < 1.0 THEN '2. 0.5-1 h'
         ELSE '3. 1+ h' END                                    AS ot_band,
    COUNT(*)                                                  AS shifts,
    ROUND(1.0 * SUM(units_defective) / SUM(units_produced), 4) AS defect_rate
FROM v_shift_kpis
GROUP BY line, ot_band
ORDER BY line, ot_band;

-- name: staffing_impact
-- What happens on understaffed shifts (more than one person short)
SELECT
    is_understaffed,
    COUNT(*)                                                  AS shifts,
    ROUND(AVG(avg_ot_per_worker), 2)                          AS avg_ot_per_worker,
    ROUND(1.0 * SUM(units_produced) / SUM(units_planned), 4)  AS plan_attainment,
    ROUND(1.0 * SUM(units_defective) / SUM(units_produced), 4) AS defect_rate,
    ROUND(SUM(labor_cost) / SUM(units_produced - units_scrapped), 2) AS labor_cost_per_good_unit
FROM v_shift_kpis
GROUP BY is_understaffed;

-- name: attrition_by_crew
-- Turnover: separations over the period vs average headcount, annualized
WITH seps AS (
    SELECT line, shift, COUNT(*) AS separations,
           SUM(CASE WHEN julianday(termination_date) - julianday(hire_date) < 90 THEN 1 ELSE 0 END) AS early_separations
    FROM workers
    WHERE termination_date IS NOT NULL
    GROUP BY line, shift
),
hc AS (
    SELECT line, shift, AVG(rostered) AS avg_headcount, COUNT(DISTINCT date) AS days
    FROM v_shift_kpis GROUP BY line, shift
)
SELECT
    hc.line, hc.shift,
    ROUND(hc.avg_headcount, 1)                                AS avg_headcount,
    COALESCE(seps.separations, 0)                             AS separations,
    COALESCE(seps.early_separations, 0)                       AS separations_under_90_days,
    ROUND(COALESCE(seps.separations, 0) / hc.avg_headcount * (365.0 / 183), 4) AS annualized_turnover
FROM hc
LEFT JOIN seps ON seps.line = hc.line AND seps.shift = hc.shift
ORDER BY annualized_turnover DESC;

-- name: cert_compliance
-- Governance: share of worker-shifts staffed by someone without a valid line certification
SELECT
    line,
    SUM(CASE WHEN absent = 0 THEN 1 ELSE 0 END)               AS worker_shifts,
    SUM(CASE WHEN absent = 0 AND has_valid_cert = 0 THEN 1 ELSE 0 END) AS uncertified_worker_shifts,
    ROUND(1.0 * SUM(CASE WHEN absent = 0 AND has_valid_cert = 0 THEN 1 ELSE 0 END)
          / SUM(CASE WHEN absent = 0 THEN 1 ELSE 0 END), 4)   AS uncertified_share,
    COUNT(DISTINCT CASE WHEN absent = 0 AND has_valid_cert = 0 THEN worker_id END) AS workers_affected
FROM v_worker_shift
GROUP BY line
ORDER BY uncertified_share DESC;

-- name: cert_compliance_quality
-- Do shifts with uncertified workers on the line produce more defects? (within line)
SELECT
    line,
    CASE WHEN uncertified_present > 0 THEN 'Uncertified worker present'
         ELSE 'Fully certified crew' END                      AS crew_status,
    COUNT(*)                                                  AS shifts,
    ROUND(1.0 * SUM(units_defective) / SUM(units_produced), 4) AS defect_rate
FROM v_shift_kpis
GROUP BY line, crew_status
ORDER BY line, crew_status;

-- name: expiring_certs
-- Action list: certifications that expire in the 60 days after the period ends
SELECT c.worker_id, w.line, w.shift, c.cert_name, c.expiry_date
FROM certifications c
JOIN workers w ON w.worker_id = c.worker_id
WHERE w.termination_date IS NULL
  AND c.expiry_date BETWEEN '2026-12-01' AND '2027-01-29'
  AND NOT EXISTS (   -- skip if already renewed
      SELECT 1 FROM certifications c2
      WHERE c2.worker_id = c.worker_id AND c2.cert_name = c.cert_name
        AND c2.expiry_date > c.expiry_date)
ORDER BY c.expiry_date;

-- name: downtime_by_reason
SELECT
    downtime_reason,
    COUNT(*)                                                  AS events,
    SUM(downtime_minutes)                                     AS total_minutes,
    ROUND(SUM(downtime_minutes) / 60.0, 1)                    AS total_hours,
    ROUND(AVG(downtime_minutes), 0)                           AS avg_minutes_per_event
FROM v_shift_kpis
WHERE downtime_reason IS NOT NULL
GROUP BY downtime_reason
ORDER BY total_minutes DESC;

-- name: cert_gap_root_cause
-- Why are uncertified people on the line: new hires not yet certified, or tenured staff whose cert lapsed?
SELECT
    CASE WHEN is_new_hire = 1 THEN 'New hire, not yet certified (<90 days)'
         ELSE 'Tenured worker, certification lapsed' END     AS cause,
    COUNT(*)                                                  AS uncertified_worker_shifts,
    COUNT(DISTINCT worker_id)                                 AS workers
FROM v_worker_shift
WHERE absent = 0 AND has_valid_cert = 0
GROUP BY cause
ORDER BY uncertified_worker_shifts DESC;

-- name: shortage_by_line_shift
-- Recommendation 4: where material shortages hit, to prioritize kitting / staging reviews
SELECT
    line, shift,
    COUNT(*)                                                  AS shortage_events,
    ROUND(SUM(downtime_minutes) / 60.0, 1)                    AS downtime_hours,
    -- units the crew would have built in that time at standard rate (510-minute shift, 8 paid hours)
    ROUND(SUM(downtime_minutes) / 510.0 * MAX(target_crew) * 8 * MAX(std_units_per_labor_hour), 0)
                                                              AS est_units_lost,
    SUM(CASE WHEN weekday IN ('Mon', 'Fri') THEN 1 ELSE 0 END) AS events_mon_fri
FROM v_shift_kpis
WHERE downtime_reason = 'Material shortage'
GROUP BY line, shift
ORDER BY downtime_hours DESC;

-- name: absence_gap_mon_fri
-- Recommendation 3: average people short per crew on Mon/Fri vs midweek, to size float coverage
SELECT
    line, shift,
    ROUND(AVG(CASE WHEN weekday IN ('Mon', 'Fri') THEN headcount_gap END), 2) AS avg_gap_mon_fri,
    ROUND(AVG(CASE WHEN weekday NOT IN ('Mon', 'Fri') THEN headcount_gap END), 2) AS avg_gap_midweek,
    ROUND(AVG(CASE WHEN weekday IN ('Mon', 'Fri') THEN overtime_hours END), 1) AS avg_ot_hours_mon_fri,
    ROUND(AVG(CASE WHEN weekday NOT IN ('Mon', 'Fri') THEN overtime_hours END), 1) AS avg_ot_hours_midweek
FROM v_shift_kpis
GROUP BY line, shift
ORDER BY avg_gap_mon_fri DESC;
