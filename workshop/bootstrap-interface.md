# Exact Gold bootstrap and model-binding interface

**Implemented locally; Spark/Direct Lake execution not yet verified.**
Only `tools\hdaa_gold.py` is required in production notebook resources.
It is self-contained and imports only standard-library modules at load time.
`notebookutils` is imported inside `_runtime_names` when publishing. There are
no PySpark imports and no dependency installation.

```python
import sys
from pathlib import Path
import notebookutils
sys.path.insert(0, str(Path(notebookutils.nbResPath) / "builtin"))
from hdaa_gold import publish_gold
gold = publish_gold(spark, source_schema, as_of="2026-10-01")
assert gold["status"] == "PASS"
```

## Preconditions and write scope

- The organizer worker's default lakehouse is the schema-enabled lakehouse that
  the OMOP publisher populated; current/default-lakehouse workspaces match.
- `source_schema` is the publisher's `omop_<12hex>` schema.
- Publisher evidence exists at
  `/lakehouse/default/Files/r-compat/publication.json`, matching actual source
  counts, types, fingerprint, CDM 5.4 and synthetic core-gate status.
- This adapter only writes a new local `gold_<16hex>` schema. The stable hash
  inputs are contract version, source schema/input fingerprint and analytical
  as-of. An incompatible or partial existing target fails without overwrite.
- A sealed rerun compares exact source/output Delta versions, counts and
  schemas, expected table set and manifest identity. It returns `reused=true`
  only after those checks. No unexplained table is adopted.
- Failure raises an exception; no PASS return is emitted. A worker must propagate
  it, not merely trust notebook service job status.

## Return structure

Below is a **type schema**, not sample clinical results. All objects are directly
JSON serializable. Counts are Python integers; rates/LOS are float or null.

```text
{
  status: "PASS",
  schema: string,                    # resolved gold_<16hex>
  fingerprint: string,               # 64 hex; includes exact source Delta versions
  reused: boolean,
  table_counts: {                     # all six persisted tables
    dim_patient: int,
    dim_date: int,
    fact_diabetes: int,
    fact_encounter: int,
    fact_inpatient_episode: int,
    gold_build_manifest: 1
  },
  kpi_contract: {
    version: "hdaa-gold-v1",
    as_of: "2026-10-01",              # or explicit runtime analytical date
    clinical_readiness: "PROVISIONAL_DOMAIN_REVIEW_REQUIRED",
    data_kind: "SYNTHETIC_TRAINING",
    hba1c_control_threshold_percent: 8,
    hba1c_control_comparison: "<",
    hba1c_window_inclusive_days: 365,
    missing_eligible_results_in_denominator: true,
    inpatient_visit_vocabulary_code: "9201",
    readmission_followup_days: 30,
    readmission_scope: "ALL_PATIENTS_COMPLETED_MERGED_INPATIENT_EPISODES",
    los_unit: "CALENDAR_DAYS",
    published_workshop_release: false
  },
  model_contract: { ...full structure described below... },
  metrics: {
    adult_t2d: int,
    eligible_diabetes: int,
    controlled: int,
    missing_eligible: int,
    inpatient_episodes: int,
    eligible_episodes: int,
    readmissions: int,
    average_los: float|null,
    excluded_hba_numeric_rows: int
  },
  manifest: {
    status: "PASS",
    data_kind: "SYNTHETIC_TRAINING",
    clinical_readiness: "PROVISIONAL_DOMAIN_REVIEW_REQUIRED",
    contract: {
      version: "hdaa-gold-v1",
      as_of: string,
      source: [workspace_name, lakehouse_name, source_schema],
      input_fingerprint: string,
      delta_versions: {source_table_name: int, ...}
    },
    fingerprint: string,
    target: [workspace_name, lakehouse_name, gold_schema],
    counts: {five_output_table_names: int, ...},
    tables: {
      output_table_name: {count: int, schema: Spark_StructType_json, delta_version: int},
      ...
    },
    metrics: { ...same fields as top-level metrics... },
    published_workshop_release: false
  }
}
```

`metrics.excluded_hba_numeric_rows` counts all source-history numeric exclusions
for the reviewed HbA1c concept set; it is QA, not a snapshot cohort denominator.
Zero inpatient rows produce average_los=null and eligible_episodes/readmissions=0.
The Gold function returns technical PASS even with zero eligible inpatient
episodes; organizers must separately pass the scenario-coverage gate.

## Full model contract

`model-contract.json` is the generated portable contract; `model_contract()` in
the self-contained module returns it without Fabric access. `publish_gold`
returns it augmented with:

- `resolved_binding`: `workspace_name`, `lakehouse_name`, `schema_name`, `as_of`.
- Each of five `tables`: `schema_name`, actual `spark_schema` (StructType JSON).
- Each `columns` entry: actual `spark_type` and `nullable` from persisted Delta,
  plus exact `name`, `source_column`, logical/model types, hidden flag,
  summarization and description.

The portable expected physical types for the pinned SQL/CDM path are:
`integer` for OMOP integer IDs, age, date parts, flags and LOS; `long` for
source_visit_count; `double` for latest_hba1c_percent; `date` for date columns;
`string` for age_band/year_month and manifest columns. **Actual runtime schema
always wins** for source-derived integer widths, and is returned explicitly:
do not invent a cast or change Direct Lake's source mapping.

`tables` includes exact source entity names, grain, keys and Direct Lake mode.
`relationships` includes exact one/many endpoints, one-to-many cardinality,
active=true and single-direction filtering. `measures` includes exact DAX name,
host table, expression, format string, clinical description, display folder and
independent Q01-Q06 query reference. `excluded_tables` describes the nonmodel
manifest table. `report_required_measures` names the three required cards.

A bootstrap can consume this dict without opening any workshop source files.
Resolve the actual model connection/OneLake or SQL endpoint from the target
environment separately; no tenant/item/connection IDs are embedded here.
This interface does not create a semantic model, agent or report, grant
participant permissions, resume/resize capacity, or claim those items are
published. Reference recipes remain unexecuted until browser/runtime acceptance.
