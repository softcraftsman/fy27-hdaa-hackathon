-- Browser SQL analytics endpoint, bind __GOLD__ to [approved_schema].
-- Save one query per project; all synthetic/provisional, read-only.

-- H1: Diabetes control by age band, missing eligible results retained.
SELECT p.age_band, COUNT_BIG(*) adult_t2d, SUM(d.eligible_flag) eligible,
       SUM(d.controlled_flag) controlled,
       1.0*SUM(d.controlled_flag)/NULLIF(SUM(d.eligible_flag),0) control
FROM __GOLD__.fact_diabetes d JOIN __GOLD__.dim_patient p ON d.person_id=p.person_id
GROUP BY p.age_band ORDER BY p.age_band;

-- H2: Denominator sensitivity is an alternative, NOT the agreed control KPI.
SELECT SUM(eligible_flag) eligible,
       SUM(CASE WHEN eligible_flag=1 THEN missing_result_flag ELSE 0 END) missing,
       1.0*SUM(controlled_flag)/NULLIF(SUM(eligible_flag),0) agreed_control,
       1.0*SUM(controlled_flag)/
       NULLIF(SUM(CASE WHEN eligible_flag=1 AND missing_result_flag=0 THEN 1 ELSE 0 END),0)
       measured_only_alternative
FROM __GOLD__.fact_diabetes;

-- H3: Readmission eligibility audit, all history.
SELECT eligible_flag, COUNT_BIG(*) episodes, SUM(readmitted_flag) readmissions
FROM __GOLD__.fact_inpatient_episode GROUP BY eligible_flag ORDER BY eligible_flag;

-- H4: LOS distribution, no source-visit weighting.
SELECT CASE WHEN los_days=0 THEN '0 days' WHEN los_days<=3 THEN '1-3 days'
            WHEN los_days<=7 THEN '4-7 days' ELSE '8+ days' END los_bucket,
       COUNT_BIG(*) episodes, SUM(source_visit_count) raw_inpatient_visits,
       AVG(CAST(los_days AS FLOAT)) mean_episode_los
FROM __GOLD__.fact_inpatient_episode
GROUP BY CASE WHEN los_days=0 THEN '0 days' WHEN los_days<=3 THEN '1-3 days'
              WHEN los_days<=7 THEN '4-7 days' ELSE '8+ days' END
ORDER BY MIN(los_days);

-- H5: Fixed-year utilization, include empty months.
SELECT d.year_month, COUNT_BIG(v.visit_occurrence_id) visits
FROM __GOLD__.dim_date d LEFT JOIN __GOLD__.fact_encounter v
ON d.calendar_date=v.visit_start_date
WHERE d.calendar_date BETWEEN '20251002' AND '20261001'
GROUP BY d.year_month ORDER BY d.year_month;

-- H6: Cohort invariants; expected zero violations, not a predicted patient count.
SELECT COUNT_BIG(*) violations FROM __GOLD__.fact_diabetes
WHERE controlled_flag>eligible_flag OR (missing_result_flag=1 AND controlled_flag=1)
OR latest_hba1c_date<'20251002' OR latest_hba1c_date>'20261001'
OR (latest_hba1c_percent IS NOT NULL AND
    (latest_hba1c_percent<=0 OR latest_hba1c_percent>30));
