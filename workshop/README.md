# HDAA: from synthetic OMOP to trustworthy decisions

**Release status: local implementation and teaching assets; live acceptance pending.** The source OMOP
foundation, Gold Spark execution, browser authoring, participant permissions,
Copilot features and deployment portability have **not** passed end-to-end
validation. No numeric answer below is a live result. All data is synthetic;
all KPI choices are provisional educational definitions awaiting domain review.
DICOM and native ontology are deferred, not prerequisites or delivered features.

## The six core steps

| Step | Outcome | Starting point |
|---|---|---|
| 1. Orient and verify access | Understand OMOP, Fabric and ownership | [Orientation](orientation.md), [access and recovery](access-and-recovery.md) |
| 2. Notebook lab | Explore standard concepts and save a local cohort | [Lab 1](labs/lab-1-notebook.md), starter and solution native notebooks |
| 3. Semantic-model lab | Reconcile five explicit measures | [Lab 2](labs/lab-2-model.md), [model contract](model/README.md) |
| 4. Data-agent lab | Ask four fixed, grounded aggregate questions | [Lab 3](labs/lab-3-agent.md), [agent instructions](agent/instructions.md) |
| 5. Report lab | Build and save a three-card report in the browser | [Lab 4](labs/lab-4-report.md), [report specification](report/README.md) |
| 6. Bridge and open hack | Test a small code change, then apply it in a team | [Copilot bridge](bridge/README.md), [six topic briefs](hack/README.md) |

Fabric login is sufficient to begin the four labs; GitHub login is needed only
for the later bridge. A successful previous lab is never an access prerequisite.
Use the coach's independently provided reference assets if any lab is blocked.
The organizer bootstrap also implements programmatic reference provisioning:
Gold contract -> Direct Lake BIM -> five-measure DAX/Spark checks -> PBIR report
and data-agent draft/published configuration definitions, with definition readback.
This path has **not been live executed**. Browser recipes remain participant
exercises and manual fallbacks, not the only provisioning path.

## Asset map

- `tools\hdaa_gold.py` (repository root): self-contained notebook-callable
  bootstrap and Spark build; `gold.py` is the participant import shim.
- [Gold/KPI contract and dictionary](GOLD-CONTRACT.md): grains, clinical boundaries,
  denominator choices, source requirements and build safety.
- `reference-queries.sql`: Q01-Q08 independent Gold aggregations; browser SQL
  analytics endpoint, not Spark-only syntax.
- `source-reconciliation.sql`: independent source-side adult cohort and latest
  result checks; Fabric Spark SQL with runtime-bound namespaces.
- `model\measures.dax`, `model\checks.dax`: paste-ready measures and optional DAX
  query-view checks; no unsupported model/report deployment API.
- `model-contract.json`: complete portable table/column/type/grain, relationship
  and DAX contract. Runtime `publish_gold` returns the same structure with
  resolved schema and actual persisted Spark types; see [bootstrap interface](bootstrap-interface.md).
- `notebooks\*.Notebook`: Fabric Git text-source notebooks with `.platform`
  logical IDs, Markdown cells and portable, deliberately unbound runtime config.
- [Notebook deployment/binding contract](notebooks/README.md): the `/fabric` Git
  sync does not create these folders directly; the bootstrap converts bundled
  native strings through `tools\hdaa_lab_assets.py`. Helpers are embedded for
  fresh sessions; writable notebooks intentionally require participant attachment.
- [Organizer/facilitator guide](facilitator/README.md): provision, rehearse,
  recover, freeze and operate; separate from participant directions.

## Local verification (no dependencies to install)

From the repository root:

```powershell
python -B -m unittest discover -s tools -p test_gold_contract.py -v
python -B -m unittest discover -s workshop\bridge -p test_exercise.py -v
python -B workshop\bridge\exercise.py
```

The first command checks pure clinical boundary oracles, generated SQL contracts,
publication safety and native notebook packaging. It does **not** execute Spark,
DAX or Fabric. The bridge uses only tiny fictional inline test cases, not exports
of workshop rows.

## Environment handoff

Organizers must provide a signed-off source manifest, exact source namespace,
participant lakehouse names, independent reference links and an aggregate answer
sheet for one frozen Gold fingerprint. See the [readiness gates](facilitator/README.md).
After a real successful reference run, organizers resolve actual reference item
names/IDs from the organizer lakehouse's `Files/r-compat/references.json` and
provide access-card links; do not assume the example names are deployed items.
`FOUNDATION_READY` means Gold is ready for the reference stage, not that the
workshop has passed acceptance. Reference-stage completion does not establish
report browser rendering, agent conversations, participant access or clinical
approval. Those checks, full pipeline execution and a second clean deployment
remain acceptance gates. Never infer workshop readiness from local tests or
definition/configuration readback alone.
