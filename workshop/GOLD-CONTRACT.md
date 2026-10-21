# Gold/KPI contract: hdaa-gold-v1

**Synthetic training only. Provisional; requires domain review.**
This is not a CMS specification, a validated clinical quality measure, or advice
for patient care. Contract changes require a new version and a fresh target
schema, reference answers and model reconciliation.

## Source and release identity

- OMOP CDM 5.4 Delta publication from the existing publisher:
  `workspace.lakehouse.omop_<first 12 hex characters of input_fingerprint>`.
  Supply all three namespace parts at runtime, not tenant-specific defaults.
- Require `status=PASS`, `data_kind=SYNTHETIC_TRAINING`,
  `clinical_readiness=CORE_GATES_PASSED_BROADER_REVIEW_REQUIRED`, a matching
  64-character fingerprint, CDM version, and verified counts/schemas for all
  required tables. The publisher's `published_workshop_release=false` is honored:
  technical success does not authorize participant release.
- Required tables: `person`, `condition_occurrence`, `measurement`,
  `visit_occurrence`, `observation_period`, `death`, `concept`,
  `concept_relationship`, `concept_ancestor`. No vocabulary extracts are shipped.
- Pin each source Delta table version before querying. Compare actual counts
  and schemas with the publication manifest. The recorded version set supports
  reproducibility while retained history remains available; it is not proof of
  a multi-table upstream transaction. Organizers must freeze an immutable
  publication and prevent source writes during handoff.
- Reject duplicate/null clinical keys, orphan person references, missing event
  dates, reversed visit/observation intervals and measurement date/timestamp
  disagreements. Invalid full birth dates fail Spark's date constructor; partial
  birth dates become unknown, never January 1 guesses.

## Clinical/business decisions

| Topic | Version 1 decision | Alternative for domain review |
|---|---|---|
| Analytical clock | Inclusive end of **2026-10-01**, UTC date grain; no `today()` | A later clock needs new source coverage and revalidation |
| Age | Full date of birth from birth timestamp, otherwise full year/month/day; calendar birthdays; Feb 29 advances March 1 in a nonleap year | A justified partial-DOB imputation with an uncertainty flag |
| Adult T2D | Age >=18 and ever diagnosed on/before as-of with active standard Condition SNOMED **44054006** or its standard active descendants; death on/before as-of excluded | Active-condition window, different hierarchy or encounter attribution |
| HbA1c identity | Active LOINC **4548-4** and active `Maps to` standard Measurement targets; identity standard concept also accepted | Broader explicitly reviewed HbA1c concept set |
| Units | Active standard UCUM `%`, Unit domain, only; no implicit conversion of mmol/mol | Explicit reviewed conversion with provenance |
| Window | 365 inclusive dates: **2025-10-02 through 2026-10-01** | Calendar year, 6 months, or a different evidence window |
| Valid numeric result | Finite `0 < value <= 30` percent; null, NaN, infinity, nonpositive and >30 excluded and counted in build QA | Domain-approved plausibility bounds |
| Latest result | Measurement date descending, then timestamp descending NULLS LAST, then unique measurement_id descending | Clinically adjudicated precedence; never nondeterministic ties |
| Diabetes eligibility | One observation period spans the entire 365-day window; adult living T2D without this evidence remains in cohort but not denominator | Merge adjacent observation periods after independent validation |
| Control | Eligible person with latest valid HbA1c **<8%** | <=8, <7 or individualized targets; none presumed equivalent |
| Missing results | Eligible people without a valid in-window result **stay in denominator** and are not controlled | Report control among measured people as a separately named statistic |
| Inpatient identity | Active standard Visit vocabulary code **9201** only | Include ER/inpatient combined 262 only after review |
| Transfer handling | Same-person overlapping or same-date inpatient visits merge into an episode using running maximum discharge; transitive overlaps merge | Sub-day transfer rules require trustworthy timestamps |
| Readmission denominator | Completed inpatient episodes, all patients/all ages, discharge +30 <= as-of, one observation period spans admission through follow-up, no death on/before follow-up | Different mortality/censoring rules; don't substitute quietly |
| Readmission numerator | Eligible episode with next merged inpatient admission strictly after discharge and <= discharge +30 days | Planned/unplanned, exclusion diagnoses: unavailable, not inferred |
| LOS | Calendar-day discharge minus admission per completed merged inpatient episode; same-day stay=0 | Midnight or hour-based definitions with reliable timestamps |

No clinical priority is inferred from the highest measurement ID; it is only a
stable tie-break. Upstream loading truncates some timestamps to dates, making
sub-day readmission or transfer claims inappropriate. Overlapping/same-day visits
are not separate readmissions. A next admission is searched across all history
before slicing index discharges: do not filter visits to the report period first.
Merge every inpatient visit starting on/before as-of, including visits whose
end date is later than as-of; a merged episode with any such ongoing transfer is
not a completed index episode. An ongoing next episode can still establish a
readmission by its admission date. Excluding ongoing visits before merging would
incorrectly turn some transfers into completed episodes.
An observed early readmission does not rescue inadequate 30-day follow-up.
Readmission/LOS are **all-patient inpatient** KPIs, not diabetes-only measures.
No planned-readmission exclusions, risk adjustment or CMS attribution is claimed.

## Gold dictionary and model grain

| Table | Grain/key | Columns and interpretation |
|---|---|---|
| `dim_patient` | One OMOP person / `person_id` | `gender_concept_id`, `birth_date`, `age_years` at as-of, `age_band` (Under 18,18-44,45-64,65+,Unknown). All persons, not only T2D. No `person.care_site_id` exists. |
| `dim_date` | One contiguous calendar date / `calendar_date` | `calendar_year`, `month_number`, `year_month`; earliest visible visit or 365-day start through as-of. Birth dates do not relate to this date dimension. |
| `fact_diabetes` | One living adult ever-T2D person at as-of / `person_id` | `as_of_date`, `eligible_flag`, latest `measurement_id`, `latest_hba1c_date`, `latest_hba1c_percent`, `missing_result_flag`, `controlled_flag`. Missing flag describes all cohort rows; use eligible filter for missing-in-denominator. |
| `fact_encounter` | One OMOP visit starting on/before as-of / `visit_occurrence_id` | `person_id`, `visit_concept_id`, `visit_start_date`, `visit_end_date`, `los_days` only if completed. Encounter Count includes all visit types; it is not episode count. |
| `fact_inpatient_episode` | One merged completed inpatient episode / `episode_id` (minimum source visit ID) | `person_id`, `admission_date`, `discharge_date`, `source_visit_count`, `next_admission_date`, `eligible_flag`, `readmitted_flag`, `los_days`. IDs not ordinal counters. |
| `gold_build_manifest` | One successfully sealed build | Version, as-of, fingerprint, PASS, JSON manifest including source Delta versions, counts and QA aggregates. Not included in the semantic model. |

## Five shared measures

1. **Patient Count** = all persons in `dim_patient`, subject to patient dimension
   filters; deliberately not a distinct count from a fact. Calendar slicers do
   not filter it. Use **Adult T2D Count** for the diabetes cohort.
2. **Encounter Count** = raw visit count by visit-start date.
3. **30-Day Readmission Rate** = sum(readmitted_flag) / sum(eligible_flag) over
   index inpatient episodes selected by **discharge date**.
4. **HbA1c Control** = sum(controlled_flag) / sum(eligible_flag) over the cohort,
   selected by **as-of date**, not result date.
5. **Average LOS** = unweighted average `los_days` over completed inpatient
   episodes selected by **discharge date**, including ineligible-for-readmission
   episodes.

Zero denominators yield blank/NULL, not 0%. Counts use 0 for empty selections;
average on no episodes is blank. A date selection excluding as-of yields no
diabetes snapshot and blank control. Changing report dates never recomputes age,
cohort membership or the snapshot result window. Native model DAX and independent
SQL are in `model\` and `reference-queries.sql`.

## Write isolation and failure semantics

`build_gold(spark, source=(...), target=(...), publication=manifest,
current_workspace_name=..., as_of="2026-10-01")` reads fully qualified source
tables only. The target must be a **different lakehouse** in the current workspace,
with a new `gold_*` schema. Source and target SQL identifiers are quoted; schema
strings are validated. No source DDL, INSERT, UPDATE, DELETE, permission change or
cloud management API is used. Actual read-only access is enforced by tenant
permissions; a parameter guard is not a security boundary.

The organizer-only `publish_gold` bootstrap adapter explicitly permits the same
default lakehouse with a **different fingerprinted schema**. It never writes
`omop_*` tables and is not a participant write/reset path. See the exact
[machine interface](bootstrap-interface.md). The canonical implementation is
`tools\hdaa_gold.py`; `workshop\gold.py` is only an import shim.

All frame, key and denominator validations run before target creation. Delta
writes use `errorifexists`; a final manifest table is written only after reload
counts and schemas match for all five outputs. A partially written schema is
quarantined: **never** connect downstream consumers unless its manifest is PASS.
There is no transactional guarantee across five tables. Failures leave partial
local outputs for a coach/organizer to inspect; rerun to a new schema, never
automatically delete or overwrite shared data. Organizer promotion is an external
gate requiring clinical review, independent source queries and cross-tool checks.

## Runtime acceptance (pending, not local test evidence)

- Verify `dim_patient` count equals the manifest's actual `person` count.
- Independently run `source-reconciliation.sql`; compare cohort membership and
  result IDs against Gold, not merely aggregate counts.
- Run Q01-Q08 in SQL, the DAX checks, agent questions and report cards with the
  same fingerprint and filter context. Exact count agreement; rates/LOS agree
  before display rounding, tolerance <=1e-9.
- Confirm shared write attempts are denied using a safe organizer-owned probe,
  and participant local writes work. Never test a denial by overwriting a source.
- Record missing/invalid result counts, zero eligible inpatient denominators and
  source coverage warnings. Zero readmission rate alone is not a useful scenario
  coverage proof; seed data is never edited to manufacture a desired answer.
