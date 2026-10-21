# Organizer and facilitator operations

**Private build guidance. Separate this from the approved participant package.**
No live readiness or participant rehearsal is claimed by this local implementation.
Current compute 429 failures remain unresolved; Active capacity is not sufficient
evidence of runnable SQL/Spark capacity.

## Ownership and handoff

Assign named people before release: environment lead (capacity, identities,
permissions, recovery assets); data lead (source/Gold freeze and queries);
domain reviewer (provisional KPI choices); facilitator (timing/demos);
coach lead (roster/escalations); GitHub lead (Copilot/browser tooling/billing);
cleanup owner (retention/export/account removal). Roles below are assignments
to fill, not accepted commitments.

## Bootstrap integration contract

The requested adapter is `tools\hdaa_gold.py`:

```python
from hdaa_gold import publish_gold
result = publish_gold(spark, source_schema, as_of="2026-10-01")
assert result["status"] == "PASS"
```

Stage **only** the self-contained `tools\hdaa_gold.py` in the bootstrap notebook's
built-in resources. Add that resource directory to `sys.path`. No pip
installation, local checkout, tenant IDs or CLI are required at notebook runtime.
The adapter reads the publisher's `/lakehouse/default/Files/r-compat/publication.json`
and resolves workspace/lakehouse from `notebookutils.runtime.context`.

The organizer default lakehouse must be the same schema-enabled lakehouse that
the existing OMOP publisher populated. It creates
`gold_<16-character policy fingerprint>`, derived from source schema, source
input fingerprint, as-of and `hdaa-gold-v1`. It returns a JSON-serializable dict
with PASS, schema, table_counts, fingerprint, KPI metadata, aggregates and full
manifest, plus the full machine-readable model contract with resolved schema and
actual Spark column types. See [the exact interface](../bootstrap-interface.md).
Source and policy changes select a new schema. A validated sealed
rerun rechecks source/output Delta versions, counts, schemas and table set; a
partial/unexplained or mutated schema fails without overwrite. Failed local
schemas require an organizer's reviewed reset; there is no auto-delete.

`build_gold` is the lower-level reusable function with explicit source/target
namespace tuples. Participants must use a separate local lakehouse. The adapter
is the **organizer-only** same-lakehouse/new-schema exception; do not expose it
as a learner reset tool. Tenant permissions, not Python guards, protect shared
data. No source table is written in either path.

The bootstrap reference stage now implements the runtime Gold-contract ->
Direct Lake BIM -> independent five-measure DAX/Spark checks -> PBIR report ->
data-agent draft/published configuration path, with definition readback for
created items. The report definition has five KPI cards and age-band/year
slicers; the participant manual exercise intentionally uses three cards and a
date-between slicer. These implementations have not been live executed.

The worker records `FOUNDATION_READY` after Gold. It records reference status,
stage, item IDs and checks in the organizer lakehouse's
`Files/r-compat/references.json`; worker PASS follows reference-code completion.
After a real successful run, use that file to resolve the actual model/report/
agent names and IDs and populate access cards. Never assume suggested learner
names identify provisioned reference items. Verify bindings to the selected Gold
release before handing out links.

A reference-stage failure can resume on the same pipeline using the retained
validated foundation without repeating data reload. Inspect the recorded
status/stage/checks before resuming; a partial reference inventory or
`FOUNDATION_READY` is not a completed workshop release. Browser model/report/
agent recipes remain participant exercises and manual recovery paths.
Definition readback and published configuration parts do **not** establish
published-service behavior. `report_browser_rendering`,
`agent_conversation_checks` and `participant_rehearsal` remain `NOT_VERIFIED`;
clinical approval and clean-target portability remain separate unchecked gates.

## Native notebook package

Run `python -B workshop\build_assets.py` only when canonical source changes.
It deterministically regenerates the four native notebook folders and exact
bundled resources under `workshop\notebooks`. The generator does not contact
Fabric. `.platform` logical IDs are stable source IDs, **not** tenant item IDs.
Dependencies deliberately have no tenant/lakehouse bindings. Git sync alone
does not attach the correct default lakehouse; runtime bootstrap/organizer setup
must rebind it before participant use.

Because the Git connection targets `/fabric`, the four notebook folders under
`workshop\notebooks` are supplied to the bootstrap as source strings rather than
created by Git sync alone. `tools\hdaa_lab_assets.py` converts them to ipynb
documents without repository access. Only the read-only Hack Starter receives
the shared default lakehouse; the writable Lab 1 pair and Gold builder remain
intentionally unbound for participant-owned lakehouse selection. The canonical
Gold helper is embedded in each initialization cell, so a fresh Spark session
needs no helper resource files or developer checkout. See the exact
[bundle and binding contract](../notebooks/README.md).

The notebooks use Fabric `notebook-content.py` text source with periodic Markdown
sections and Python cell metadata. Git import/resource support and an actual
run must still be checked in the event tenant. If a Git folder/resource path
is not supported in the chosen sync experience, the coach imports an approved
export or uploads the bundled code through the browser notebook resources pane;
do not mark native import as passed without verification.

## Three independent participant-path rehearsals (all pending)

Use three fresh least-privileged workshop accounts, not the administrator.
For each, record account alias (no passwords), timestamp, release fingerprint,
item bindings, exact observed aggregates, timings, blocked features and recovery.

1. Fabric sign-in -> shared source/Gold reads -> local cohort write. Test a
   safe permission probe on an organizer-owned disposable object, not shared
   clinical tables, to verify the shared-write restriction.
2. Start Lab 2 without Lab 1; build or access the reference model. Reconcile
   five KPIs and age/date slices to Q01-Q07 and source R01-R04.
3. Start Lab 3 without Lab 2; ask A1-A4 via reference model; verify refusal,
   actual source preference, query inspection availability and publish/open.
4. Start Lab 4 without Lab 3; build/save/reopen cards and slicers. Test manual
   fallback even if Copilot works. Do not require image-to-report.
5. Sign into the separate GitHub account/entitlement only now; open approved
   browser tooling, complete starter exercise and run tests. Verify billing
   and stop unused environments. If Codespaces is selected, measure the
   proposed <3-minute startup target.
6. Simulate a failed lab and recover within five minutes through independent
   reference access. Verify no learner can change another's private workspace.

## Release / go-no-go gates

- [ ] Source publisher PASS for full OMOP/vocabulary; actual frozen manifest,
  source coverage and exceptions reviewed. No vocabulary redistribution.
- [ ] Gold Spark run + rerun verified; partial build never consumed; person
  count, latest-result sets, unit mapping, source visit rollups and denominators
  independently reconciled. Domain reviewer signs the provisional choices.
- [ ] All five model measures, A1-A4 agent answers and three report cards match
  the frozen aggregate answer sheet with exact filters. No guessed answers.
- [ ] Second clean-target Git-sync/bootstrap run and safe rerun pass without
  source edits/local tooling; final HDAA tenant repeats readiness checks.
- [ ] Per-participant licenses, capacity, tenant switches, source permissions,
  local authoring and cross-workspace shortcut path verified.
- [ ] Realistic 50-person and up-to-100-person concurrency tests completed;
  document Spark startup separately from the approximate 10-second query target.
- [ ] Three clean participant rehearsals, feature fallbacks and reference links
  pass; guidance publication channel approved and accessible.
- [ ] GitHub access/license/policy, browser path and proposed 15-minute bridge
  approved. A scaffold build is not participant entitlement evidence.
- [ ] Nov 4 full rehearsal; proposed Nov 6 source/data freeze; Nov 9 final
  identity/capacity checks. Owners approve the actual go/no-go decision.

If the foundation is still blocked, deliver orientation/contracts/code fixtures
only and explicitly record live labs as not ready. Do not rename partial proof
artifacts as a workshop release.

## Proposed November 9 agenda (Central; hard 4 PM end)

| Time | Activity |
|---|---|
| 09:00-09:25 | Orientation, architecture and Fabric access |
| 09:25-09:55 | Lab 1: notebook (5 demo +25 practice) |
| 09:55-10:25 | Lab 2: semantic model |
| 10:25-10:35 | Break and recovery |
| 10:35-11:05 | Lab 3: data agent |
| 11:05-11:35 | Lab 4: report |
| 11:35-11:50 | GitHub Copilot bridge (proposed allocation) |
| 11:50-12:00 | Team assignment and scope |
| 12:00-12:45 | Lunch |
| 12:45-14:15 | Open hack, checkpoints after 30 and 60 minutes |
| 14:15-14:25 | Break |
| 14:25-15:00 | Parallel coached team demos |
| 15:00-15:35 | Up to six selected 4-minute plenary demos + transitions |
| 15:35-15:50 | Survey, lessons, approved export/retention |
| 15:50-16:00 | Close and workspace/environment cleanup reminders |

At 100 participants, 17-25 teams cannot all present sequentially in 35 minutes.
Use five parallel coaching stations, <=5 teams each, <=5 minutes per team plus
buffer, then representative plenary demos. At 50 participants, combine stations.
This is a feasible proposed allocation, not a confirmed room/coach roster.

## Demo and coach notes

| Demo | Key explanation | Recovery |
|---|---|---|
| Lab 1 | Standards + time + missingness define the cohort, not a source string | Solution notebook copy; Lab 2 shared Gold |
| Lab 2 | Single-direction dimensions protect denominators; explain date roles | Manifest-resolved reference model after access verification / manual browser recipe |
| Lab 3 | Ask fixed questions and inspect evidence, not persuasive prose | Manifest-resolved reference agent after chat verification / browser recipe or SQL references |
| Lab 4 | Cards inherit definitions; sketch is not image-to-report proof | Manifest-resolved report after rendering verification / manual browser recipe |
| Bridge | Small specification -> code diff -> boundary tests | Supplied solution; mark GitHub blocked if needed |

Coach intake: lab/step, account alias, error class, source fingerprint, elapsed
time, recovery used. No tokens, passwords, row data or vocabulary extracts.
Escalate after five minutes; do not make tenant-wide changes during a lab.
Prepare one coach per station plus roaming access/data leads before 100-person
delivery. Gather actual August/Inova after-action evidence if supplied; none is
included or inferred here.

## Assignments, feedback and publication

Assign teams by a published participant-alias roster with workspace owner,
topic, coach station and retention owner. Survey: confidence before/after;
hardest lab step; fallback used; whether definitions were clear; one next-use
case; accessibility issues. Collect no patient data or credentials.

Publish participant-safe docs, lab notebooks, bridge fixtures and approved
reference links separately from the private build repo. Exclude organizer
diagnostics, `.local`, vocabularies and secrets. Generate QR links only after
the actual guidance destination is approved; test them in a fresh browser
account. No fabricated QR destination is included.

Export/retain only the team's approved code, definitions and aggregate outputs
before dedicated-account cleanup. Stop Codespaces and unneeded sessions through
supported UI. Delete only organizer-inventoried workshop-owned items with
explicit ownership/scope after retention approval; shared foundations are not
part of a participant reset. No cleanup automation is included in these assets.
