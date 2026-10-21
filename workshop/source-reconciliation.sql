-- Fabric SPARK SQL, not T-SQL. Organizer reference; read only.
-- Bind __OMOP__ to namespace((workspace,lakehouse,omop_schema)).
-- Bind __GOLD__ similarly. Use frozen source versions recorded in the Gold manifest.
-- No data/vocabulary rows may be exported into participant GitHub material.

-- R01: Independently select cohort/latest IDs WITHOUT row_number.
-- Expected: a row-level set comparison of this result with fact_diabetes is empty.
WITH valid_concept AS (
  SELECT * FROM __OMOP__.concept WHERE invalid_reason IS NULL
    AND DATE '2026-10-01' BETWEEN valid_start_date AND valid_end_date
), diabetes_root AS (
  SELECT concept_id FROM valid_concept WHERE vocabulary_id='SNOMED'
    AND concept_code='44054006' AND standard_concept='S' AND domain_id='Condition'
), diabetes_codes AS (
  SELECT concept_id FROM diabetes_root UNION
  SELECT descendant_concept_id FROM __OMOP__.concept_ancestor
  WHERE ancestor_concept_id IN (SELECT concept_id FROM diabetes_root)
), lab_source AS (
  SELECT concept_id FROM valid_concept WHERE vocabulary_id='LOINC' AND concept_code='4548-4'
), lab_target AS (
  SELECT concept_id FROM lab_source UNION
  SELECT concept_id_2 FROM __OMOP__.concept_relationship
  WHERE concept_id_1 IN (SELECT concept_id FROM lab_source) AND relationship_id='Maps to'
    AND invalid_reason IS NULL
    AND DATE '2026-10-01' BETWEEN valid_start_date AND valid_end_date
), candidates AS (
  SELECT m.* FROM __OMOP__.measurement m
  JOIN valid_concept c ON m.measurement_concept_id=c.concept_id
  JOIN valid_concept u ON m.unit_concept_id=u.concept_id
  WHERE c.concept_id IN (SELECT concept_id FROM lab_target)
    AND c.standard_concept='S' AND c.domain_id='Measurement'
    AND u.vocabulary_id='UCUM' AND u.concept_code='%'
    AND u.standard_concept='S' AND u.domain_id='Unit'
    AND m.measurement_date BETWEEN DATE '2025-10-02' AND DATE '2026-10-01'
    AND m.value_as_number > 0 AND m.value_as_number <= 30
    AND NOT isnan(cast(m.value_as_number AS DOUBLE))
), latest AS (
  SELECT x.* FROM candidates x WHERE NOT EXISTS (
    SELECT 1 FROM candidates y WHERE y.person_id=x.person_id AND
      (y.measurement_date > x.measurement_date OR
       (y.measurement_date=x.measurement_date AND (
         (y.measurement_datetime IS NOT NULL AND x.measurement_datetime IS NULL) OR
         y.measurement_datetime > x.measurement_datetime OR
         ((y.measurement_datetime=x.measurement_datetime OR
            (y.measurement_datetime IS NULL AND x.measurement_datetime IS NULL))
           AND y.measurement_id > x.measurement_id)))))
), people AS (
  SELECT person_id, coalesce(to_date(birth_datetime),
    CASE WHEN month_of_birth IS NOT NULL AND day_of_birth IS NOT NULL
      THEN make_date(year_of_birth,month_of_birth,day_of_birth) END) birth_date
  FROM __OMOP__.person
), expected AS (
  SELECT p.person_id, m.measurement_id,
    CASE WHEN EXISTS (SELECT 1 FROM __OMOP__.observation_period o
      WHERE o.person_id=p.person_id AND o.observation_period_start_date <= DATE '2025-10-02'
        AND o.observation_period_end_date >= DATE '2026-10-01') THEN 1 ELSE 0 END eligible_flag
  FROM people p LEFT JOIN latest m ON p.person_id=m.person_id
  WHERE p.birth_date <= DATE '2008-10-01'
    AND NOT EXISTS (SELECT 1 FROM __OMOP__.death d
      WHERE d.person_id=p.person_id AND d.death_date <= DATE '2026-10-01')
    AND EXISTS (SELECT 1 FROM __OMOP__.condition_occurrence co
      JOIN valid_concept c ON co.condition_concept_id=c.concept_id
      WHERE co.person_id=p.person_id AND co.condition_start_date <= DATE '2026-10-01'
        AND c.standard_concept='S' AND c.domain_id='Condition'
        AND c.concept_id IN (SELECT concept_id FROM diabetes_codes))
), actual AS (
  SELECT person_id,measurement_id,eligible_flag FROM __GOLD__.fact_diabetes
)
SELECT 'expected_only' difference, * FROM (SELECT * FROM expected EXCEPT SELECT * FROM actual)
UNION ALL
SELECT 'actual_only' difference, * FROM (SELECT * FROM actual EXCEPT SELECT * FROM expected);

-- R02: Independent all-person / raw-visit reconciliation, both differences must be 0.
SELECT (SELECT count(*) FROM __OMOP__.person) -
       (SELECT count(*) FROM __GOLD__.dim_patient) person_difference,
       (SELECT count(*) FROM __OMOP__.visit_occurrence
        WHERE visit_start_date <= DATE '2026-10-01') -
       (SELECT count(*) FROM __GOLD__.fact_encounter) encounter_difference;

-- R03: Independent raw-visit membership audit of every completed Gold episode.
-- Expected: zero rows. Completed visits belonging to an ongoing merged episode
-- are intentionally NOT required to appear in a completed index episode.
SELECT e.episode_id
FROM __GOLD__.fact_inpatient_episode e
LEFT JOIN (
  SELECT v.* FROM __OMOP__.visit_occurrence v
  JOIN __OMOP__.concept c ON v.visit_concept_id=c.concept_id
  WHERE c.vocabulary_id='Visit' AND c.concept_code='9201' AND c.standard_concept='S'
    AND c.domain_id='Visit' AND c.invalid_reason IS NULL
    AND DATE '2026-10-01' BETWEEN c.valid_start_date AND c.valid_end_date
    AND v.visit_start_date <= DATE '2026-10-01'
) v ON e.person_id=v.person_id AND v.visit_start_date <= e.discharge_date
     AND v.visit_end_date >= e.admission_date
GROUP BY e.episode_id,e.source_visit_count,e.admission_date,e.discharge_date
HAVING count(v.visit_occurrence_id) <> e.source_visit_count
    OR min(v.visit_occurrence_id) <> e.episode_id
    OR min(v.visit_start_date) <> e.admission_date
    OR max(v.visit_end_date) <> e.discharge_date;

-- R04: Independent episode follow-up/numerator audit using correlated EXISTS.
-- Expected: zero rows; an episode cannot readmit to itself.
SELECT e.episode_id
FROM __GOLD__.fact_inpatient_episode e
WHERE e.eligible_flag <> CASE WHEN date_add(e.discharge_date,30) <= DATE '2026-10-01'
  AND EXISTS (SELECT 1 FROM __OMOP__.observation_period o
    WHERE o.person_id=e.person_id AND o.observation_period_start_date <= e.admission_date
      AND o.observation_period_end_date >= date_add(e.discharge_date,30))
  AND NOT EXISTS (SELECT 1 FROM __OMOP__.death d WHERE d.person_id=e.person_id
    AND d.death_date <= date_add(e.discharge_date,30)) THEN 1 ELSE 0 END
OR e.readmitted_flag <> CASE WHEN e.eligible_flag=1 AND EXISTS (
  SELECT 1 FROM __GOLD__.fact_inpatient_episode n WHERE n.person_id=e.person_id
    AND n.admission_date > e.discharge_date
    AND n.admission_date <= date_add(e.discharge_date,30)) THEN 1 ELSE 0 END
OR e.los_days <> datediff(e.discharge_date,e.admission_date);
