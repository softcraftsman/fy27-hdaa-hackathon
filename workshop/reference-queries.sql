-- Fabric SQL analytics endpoint (T-SQL). Replace __GOLD__ with [approved_schema].
-- Select the participant lakehouse endpoint first. Read only; run one query at a time.
-- All-history context unless an explicit WHERE is added; as-of is 2026-10-01.

-- Q01: Patient Count. Date slicers do not change this measure.
SELECT COUNT_BIG(*) AS patient_count FROM __GOLD__.dim_patient;

-- Q02: Encounter Count. For the reporting year use the commented filter.
SELECT COUNT_BIG(*) AS encounter_count FROM __GOLD__.fact_encounter;
-- WHERE visit_start_date BETWEEN '20251002' AND '20261001';

-- Q03: 30-Day Readmission Rate, all patients, index discharge date.
SELECT COALESCE(SUM(readmitted_flag),0) AS readmissions,
       COALESCE(SUM(eligible_flag),0) AS eligible_episodes,
       1.0 * SUM(readmitted_flag) / NULLIF(SUM(eligible_flag),0) AS readmission_rate
FROM __GOLD__.fact_inpatient_episode;
-- WHERE discharge_date BETWEEN '20251002' AND '20261001';

-- Q04: HbA1c Control. Missing eligible results remain in denominator.
SELECT COALESCE(SUM(controlled_flag),0) AS controlled,
       COALESCE(SUM(eligible_flag),0) AS eligible_diabetes,
       COALESCE(SUM(CASE WHEN eligible_flag=1 THEN missing_result_flag ELSE 0 END),0)
         AS missing_eligible,
       1.0 * SUM(controlled_flag) / NULLIF(SUM(eligible_flag),0) AS hba1c_control
FROM __GOLD__.fact_diabetes WHERE as_of_date='20261001';

-- Q05: Average LOS, not weighted by source visit count.
SELECT COUNT_BIG(*) AS completed_inpatient_episodes,
       AVG(CAST(los_days AS FLOAT)) AS average_los
FROM __GOLD__.fact_inpatient_episode;

-- Q06: Adult T2D count by age band, including zero-eligible groups.
SELECT p.age_band, COUNT_BIG(*) AS adult_t2d_count,
       SUM(d.eligible_flag) AS eligible_diabetes,
       SUM(d.controlled_flag) AS controlled,
       1.0 * SUM(d.controlled_flag) / NULLIF(SUM(d.eligible_flag),0) AS hba1c_control
FROM __GOLD__.fact_diabetes d
JOIN __GOLD__.dim_patient p ON p.person_id=d.person_id
GROUP BY p.age_band ORDER BY p.age_band;

-- Q07: Reporting-year encounter counts by month. Zero months included.
SELECT c.year_month, COUNT_BIG(e.visit_occurrence_id) AS encounter_count
FROM __GOLD__.dim_date c LEFT JOIN __GOLD__.fact_encounter e
ON c.calendar_date=e.visit_start_date
WHERE c.calendar_date BETWEEN '20251002' AND '20261001'
GROUP BY c.year_month ORDER BY c.year_month;

-- Q08: Per-person latest-result audit; run privately, never paste row values into AI.
SELECT COUNT_BIG(*) AS adult_t2d_count,
       COUNT_BIG(measurement_id) AS measured_cohort_count,
       COUNT_BIG(*)-COUNT_BIG(measurement_id) AS missing_cohort_count,
       MIN(latest_hba1c_date) AS earliest_selected_date,
       MAX(latest_hba1c_date) AS latest_selected_date
FROM __GOLD__.fact_diabetes;
