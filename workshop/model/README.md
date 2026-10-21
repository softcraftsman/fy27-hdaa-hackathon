# Reference Direct Lake semantic-model contract

**Model contract and browser exercise; live acceptance pending.** Organizer
bootstrap code also implements runtime Direct Lake BIM provisioning from the
Gold contract, independent five-measure DAX/Spark checks and definition readback.
That path has not been live executed; browser authoring below is the participant
exercise/manual fallback, not the only provisioning path. Do not attach a model
to a Gold schema lacking a PASS manifest.
The five physical table names below are retained for paste-ready DAX; use friendly
descriptions/display folders rather than renaming only one side of the contract.

## Source and binding

In the participant workspace, open the schema-enabled lakehouse with organizer
provided **table shortcuts** to the five shared read-only Gold Delta tables.
Create a new semantic model from those tables through the lakehouse browser
experience; select the approved Gold schema, not `dbo` by assumption. Save as
`HDAA My Clinical Model`. If creation/model editing is unavailable, use the coach's
reference model with Build permission; this does not require a Lab 1 output.
After a real successful reference run, the coach resolves its actual name/ID
from the organizer lakehouse's `Files/r-compat/references.json`, verifies its
binding to the selected Gold release and provides the access-card link.
`HDAA My Clinical Model` is a suggested learner name, not proof of a deployed item.

For the conservative Direct Lake-on-SQL path, all tables must be visible in one
participant lakehouse/SQL endpoint. Do not mix local Lab 1 output and a second
SQL endpoint in one model. Direct Lake-on-OneLake is a separate option requiring
tenant rehearsal, not a silent fallback. Inspect model storage/source settings;
browser labels and capabilities can vary. Use actual resolved lakehouse/endpoint
bindings; no tenant IDs or connections belong in this source package.

## Relationships (all active, single direction from dimension to fact)

| One side | Many side | Types |
|---|---|---|
| `dim_patient.person_id` | `fact_diabetes.person_id` | Whole number / whole number |
| `dim_patient.person_id` | `fact_encounter.person_id` | Whole number / whole number |
| `dim_patient.person_id` | `fact_inpatient_episode.person_id` | Whole number / whole number |
| `dim_date.calendar_date` | `fact_diabetes.as_of_date` | Date / date |
| `dim_date.calendar_date` | `fact_encounter.visit_start_date` | Date / date |
| `dim_date.calendar_date` | `fact_inpatient_episode.discharge_date` | Date / date |

Force one-to-many, even when `fact_diabetes` currently has unique patient IDs:
no automatic bidirectional one-to-one shortcut. Remove incorrectly autodetected
relationships. Never join facts to facts, date to date through fact tables, or
patients to dates through birth dates. Do not add admission-date or result-date
relationships in this version. Source dates have no time component.

Use `dim_date` as the conformed calendar; mark as date table where the browser
supports it. `year_month` sorts chronologically as YYYY-MM. Date filters select
visits by start and inpatient episodes by discharge. They do not filter Patient
Count, and select the diabetes snapshot only if as-of is included.

## Types and metadata

- IDs, age, date parts, flags and LOS: Whole number. All IDs: Do not summarize.
- Calendar/birth/as-of/event dates: Date. Latest HbA1c: Decimal number matching
  the source Double, displayed as `0.0` **not a Power BI percentage**: stored 7.5
  means 7.5%, not 750%. Don't cast a Direct Lake source to a different type
  just for display.
- Hide technical IDs, birth date, raw numeric flags, latest measurement ID,
  next-admission date and aggregatable base columns. Keep `age_band`,
  `calendar_date`, `calendar_year`, `year_month` visible. Hide patient-level
  details from conversational use; hidden columns are **not** an access control.
- Provide each table's grain description from `GOLD-CONTRACT.md`.
- Add explicit measures from `measures.dax`. Host Patient Count on dim_patient;
  diabetes measures on fact_diabetes; encounters on fact_encounter; readmission
  and LOS measures on fact_inpatient_episode. Group under `HDAA KPIs` / `QA`.
- Count formats: `#,##0`; rates: `0.0%`; Average LOS: `0.0 "days"`.
- Copy these descriptions: Patient Count = all synthetic persons, unaffected by
  calendar filters; Encounter Count = all raw visits by start date; Readmission
  = eligible completed merged inpatient episodes by discharge, all patients;
  Control = eligible adult living T2D, missing results retained, latest <8%;
  LOS = completed inpatient episode calendar days, not raw visit average.

## AI-ready glossary and instructions

Use synonyms: HbA1c / A1c / glycated hemoglobin; T2D / type 2 diabetes;
LOS / length of stay; readmission / repeat inpatient admission.
Include `Synthetic educational data; provisional definitions; as-of 2026-10-01`
in the model description. "Last year" is ambiguous: ask for a date range; the
fixed question set uses 2025-10-02 to 2026-10-01 explicitly.

If the tenant exposes **Prep data for AI**, use its browser UI to select an
aggregate-focused schema and enter these definitions and fixed questions.
Do not promise Copilot or a model API can configure all AI-specific settings.
Keep raw OMOP/vocabulary and participant row outputs out of the agent sources.

## Verification and recovery

Run `checks.dax` in the browser if query view is available, otherwise create a
report table with the five measures and QA counts. Compare Q01-Q07 SQL with
the exact same patient/date filters and frozen fingerprint. Check no-result
control is blank when denominator=0, zero numerator with nonzero denominator is
0%, and missing eligible labs do not shrink the denominator. Compare both an
age-band slice and all-history totals. Source R01-R04 are organizer checks.

For report Copilot, organizers must verify Q&A is on and implicit measures are
not disabled if the current feature requires it. Use explicit measures in the
report even when that compatibility switch permits implicit ones. If policy
requires disabling implicit measures, use manual report layout instead.

Save/reopen in the browser and confirm relationships and formats persisted.
If blocked for five minutes, use the coach's Build-enabled reference model;
do not create unsupported local tooling, change tenant settings, or widen shared
permissions. The runtime acceptance sheet must record actual results, not
predicted counts.
Reference-stage failure may resume through the same pipeline without reloading
the retained validated foundation. Until a real reference run succeeds and the
coach verifies participant access, use the manual recipe or mark execution
blocked. Programmatic model checks do not replace browser or participant rehearsal.
