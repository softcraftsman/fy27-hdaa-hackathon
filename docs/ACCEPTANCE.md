# HDAA release acceptance

Use executed evidence, not file presence, to sign off a workshop release.
Until the required gates pass, the project is a development build.

## Data foundation

- [ ] Full CSV-reader checksums match Python for all profiled tables.
- [ ] Boundary records round-trip through real OMOP column types and JDBC bulk.
- [ ] All 18 synthetic source tables reconcile.
- [ ] All nine full vocabulary tables reconcile without pruning or truncation.
- [ ] Person keys, visit dates and clinical references pass.
- [ ] Source-to-OMOP diabetes/HbA1c concepts, values, units and counts reconcile.
- [ ] Broader vocabulary mapping gaps and clinical fidelity receive domain review.
- [ ] Every published Delta count/type matches its build contract.
- [ ] Publication rerun reuses only manifest-verified tables.
- [ ] The approximately 2,500-patient population has sufficient measured cohort coverage.

## Deployment

- [ ] A clean target is populated through Git sync and one entry pipeline run.
- [ ] Runtime notebook, lakehouse and SQL bindings resolve without source edits.
- [ ] Authorized vocabulary input is external; no developer-local dependencies.
- [ ] Successful rerun is safe; incomplete/unowned data is never silently overwritten.
- [ ] Capacity/region, licensing, permissions and package egress prerequisites are documented.
- [ ] Git contains no credentials, vocabulary extracts, local proof logs or row exports.

## Teaching and delivery

- [ ] Gold grain, time windows, missing-result denominators and transfer/readmission policy approved.
- [ ] Five semantic measures match independent Gold reference queries.
- [ ] Model relationships filter predictably without fact-to-fact ambiguity.
- [ ] Data-agent fixed questions match reference queries with aggregate-only answers.
- [ ] Report cards/slicers match the model; browser/manual fallback works.
- [ ] Every lab has an executable starter, solution, success check and recovery path.
- [ ] A least-privileged participant completes each lab without local installations.
- [ ] GitHub Copilot bridge access/licensing and bounded code exercise work.
- [ ] Three independent participant-path rehearsals pass.
- [ ] Concurrent load is measured at the planned 50 participants and design maximum 100.
- [ ] Facilitator timing, coach escalation, continuation and readouts fit the 4 PM finish.
- [ ] Release source/data versions are frozen and owners approve the go/no-go decision.

## Approval boundaries

No participant access is granted by the build. KPI definitions are provisional
until domain approval. DICOM and native ontology are deferred. Licensing,
tenant consent, actual concurrent-user behavior and customer-facing clinical
interpretation cannot be approved by an automated build.
