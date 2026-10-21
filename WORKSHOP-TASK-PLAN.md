# HDAA Workshop: Analysis and Proposed Task Plan

Review draft: October 19, 2026; implementation update October 21. Local workshop
assets are implemented; live clinical conversion and deployment acceptance
remain incomplete.

## Recommendation

### Overnight execution authorization - October 20

The core build is authorized through data foundation, Git bootstrap, Gold/KPIs,
four labs, the GitHub Copilot bridge and delivery rehearsal assets. DICOM and
ontology are deferred. Use the existing F8 only: resume the explicitly approved
capacity if paused, do not scale it or deliberately cycle an active capacity,
and retry compute throttling within a bounded window. Retain successful
build/demo resources, remove failed disposable probes with verified ownership,
and do not grant participant access. Create local Git commits only; repository
upload and remote configuration remain with the operator.

The native bootstrap notebook/pipeline and self-contained worker are packaged
under `fabric`. Configuration and licensed vocabulary remain external;
the worker generates Synthea in Fabric, resolves target bindings, enforces
source/vocabulary/clinical gates and publishes Delta/Gold. Pipeline preparation
and worker execution are separate activities to avoid retaining an idle Spark
session throughout conversion. This implementation is not yet a passed
Git-sync/clean-target acceptance gate.

The reference experience is implemented as runtime item definitions: the Gold
contract drives a Direct Lake model, five DAX measures are checked against
independent Spark aggregates, and a PBIR report and data-agent configurations
bind to the resolved model. Definitions are read back, never silently replaced.
`FOUNDATION_READY` permits reference-stage recovery without reloading verified
data. Report rendering, agent conversations, participant access/concurrency and
clinical sign-off remain separate gates; no live reference artifacts have yet
been proven. Four guided lab paths, the bridge and recovery materials are
included under `workshop`. Bootstrap also provisions the four self-contained
lab/recovery notebooks from bundled sources; writable notebooks remain unbound
to protect organizer-owned data. Data-agent publication uses the supported
staging publish endpoint and verifies its published configuration rather than
assuming draft definition parts make an agent live.

A bounded local driver is running with evidence under
`.local\overnight-full-20261021`. It guards the approved F8, retries only
pre-job capacity failures with verified cleanup, runs the generalized parser
proof, 100-patient conversion, Delta publication/rerun, then attempts the
packaged 2,500-patient bootstrap and rerun. It stops on semantic failures instead
of replaying large loads. The initial driver was stopped before any cloud item
creation while adding the full continuation; the workspace was verified empty.
The first current parser attempt was again rejected before execution with
`CapacityLimitExceeded`; the approved F8 remained `Active`, so the driver entered
its bounded 15-minute wait without scaling or cycling it.

The overnight controller subsequently stopped after six clean pre-job capacity
rejections. No parser notebook job was admitted, and no downstream build stage
completed. Its isolated Azure CLI token request then timed out; the process
reported a large elapsed-time jump, consistent with host suspension but not
proof of its cause. The stopped process had loaded an earlier driver revision,
so its stale `RUNNING` journal was corrected to `BLOCKED` after completion was
observed. Current code journals token timeouts and checks both UTC and elapsed
retry deadlines before checking capacity after a wait. The original retry
window has elapsed; no replacement run was started.

The 2,500-patient synthetic source population has been generated and passed
local source-schema/reference checks across all 18 tables. Measured coverage:
316 type-2-diabetes patients, all 316 with HbA1c; 64,447 numeric HbA1c observations
across 1,662 patients, with one unit representation. These are synthetic-source
aggregates, not verified OMOP or Gold results. Inputs and manifests remain
excluded from Git in `.local\synthea-workshop-2500`.

Build HDAA as a new workshop using the AMC workshop's reusable generation,
deployment, validation, and teaching patterns. Do not copy the entire AMC
solution and rename it: HDAA changes the clinical data contract from
Synthea/CMS quality facts to OMOP CDM v5.4. DICOM and native ontology inclusion
will be decided after feasibility checks, not treated as confirmed core scope.

Separate a small reusable healthcare-data foundation from event-specific
configuration and teaching material. Start with reusable notebooks in this
workspace; decide on a separate shared repository/package only if maintaining
multiple workshops warrants it. Leave the AMC workshop unchanged until any
backport is separately approved.

## Deployment contract: Git sync, then run the bootstrap pipeline

The user's deployment goal is a new tenant where, after connecting and syncing
the private Git repository, an organizer runs one Fabric bootstrap pipeline to
start setup. The delivered solution must not depend on this development
computer, `.local` proof inputs, copied temporary-workspace identifiers, manual
notebook execution, or source-code edits for the new environment. The current
local runners are compatibility evidence, not the deployment deliverable.

- Keep deployable notebook, pipeline, configuration, and supported artifact
  definitions in Git. Pin runtime dependencies and make supporting code available
  to pipeline-run notebooks without requiring a local checkout or Azure CLI.
- Keep environment-specific settings separate from reusable code. Discover or
  rebind target resources at deployment/runtime; verify notebook references,
  SQL connections, lakehouse bindings, and downstream model/report bindings
  against the actual target. Never reuse development-tenant credentials or
  resource identifiers as production defaults.
- Let the bootstrap pipeline validate prerequisites, create or resolve
  schema-enabled lakehouses and required conversion resources, prepare the
  synthetic source, load vocabulary, convert to OMOP, publish validated Delta
  outputs, and orchestrate downstream setup in dependency order. Additional
  notebook runs or local proof scripts must not be required of the organizer.
- Make reruns explicit and safe: compare configuration and input fingerprints,
  distinguish reusable completed stages from incomplete work, reject
  incompatible existing resources, and publish only a coherent validated
  release. Emit stage status and actionable failures rather than silently
  skipping unmet prerequisites.
- Document the unavoidable one-time tenant prerequisites: capacity and workspace
  readiness, Git access/sync, required tenant settings, execution-identity
  permissions and connection authorization, plus an approved accessible source
  for the licensed vocabulary. Git does not carry permissions, credentials, or
  the vocabulary itself. The pipeline must check these prerequisites before
  expensive work and explain missing configuration.

**Acceptance:** synchronize the repository into a clean target workspace, supply
only documented environment configuration and authorized inputs, and run the
bootstrap pipeline without source edits or local tools. Verify all required
bindings and outputs, then rerun to prove safe recovery/reuse. A second clean
deployment is required before calling this portability proven; the final HDAA
tenant must pass its own readiness checks. This end-to-end path is implemented
locally but not yet verified in Fabric.

Local source control uses `main`. Ignore rules exclude `.local`, `.vocabulary`,
and Python caches; unrelated `.vscode` content is outside the staged project.
Licensed vocabulary, row exports, credentials and private evidence must remain
untracked. A private remote repository and the Fabric Git connection have not
yet been configured.

## Sources and scope

- HDAA source: `HDDA_Workshop_Outline_and_Reference_Guide.docx`, draft v0.1,
  in the supplied OneDrive workshop folder. References below use its section
  numbers, not Word page numbers.
- AMC source: `C:\Fabric\fy27_amc_hackathon`, including all five notebook
  entry points, the generation and typed-Silver notebook bodies, Variable
  Library, pipeline, modeling guidance, deployment/verification tools,
  participant guidance, and historical delivery reports.
- The HDAA workspace was empty at the start of this review.
- This was a local document/source analysis, not a live Fabric deployment or
  confirmation of current service availability. Historical AMC execution
  evidence is useful prior art, not proof of HDAA readiness.
- **Plan requirement** means stated in the supplied outline.
  **Recommendation** means an engineering or delivery safeguard proposed here.
  Owners are proposed assignments based on the outline, not accepted commitments.

## What can be reused

| Existing asset | Assessment | Proposed treatment |
|---|---|---|
| `01 - Generate Synthea Data` | Strongest reuse candidate. Already has configurable geography/population, patient and clinician seeds, release/checksum checks, Java compatibility, a manifest, and cache-input matching. | Preserve these mechanisms; remove AMC naming, make optional facility enrichment separable, explicitly capture module/export settings, and verify compatibility with the selected OMOP converter. Pin the simulation end date for workshop reproducibility. |
| `02 - Transform Synthea Bronze to Silver` | Reusable typed-ingestion logic, but produces Synthea tables under `dbo`, not OMOP. It also requires facility supplements and Organization/Location FHIR outputs. | Retain only the staging functionality the chosen conversion path actually needs. Separate optional facility enrichment rather than making it a prerequisite for every future workshop. |
| `03 - Ingest CMS Data to Bronze` | Public CMS ingestion is not required by the HDAA morning labs. | Keep outside the core path. Reuse only if an explicitly approved open-hack topic needs authoritative CMS context. |
| `04 - Build Source-Separated Silver` | Coupled to CMS manifests, Synthea staging, and AMC-specific enrichment. | Reuse provenance and schema-separation patterns, not the notebook unchanged. Introduce an OMOP-specific Silver path. |
| `05 - Build Gold Dimensional Model` | Builds AMC quality facts, benchmarks, and demo Star Ratings, not OMOP Gold. | Build HDAA Gold separately. Carry forward publication run IDs, validation gates, stable-key patterns where appropriate, and explicit synthetic provenance. |
| Variable Library and schema-enabled lakehouse definitions | Good configuration/deployment foundation; names and settings are AMC-specific. | Create neutral configuration with an HDAA value set. Preserve schema-enabled Bronze/Silver/Gold and runtime lakehouse resolution. |
| Two semantic models and Fabric IQ ontology | Existing definitions bind AMC Gold tables and have target-environment connections. | Reuse generation/rebinding approaches, but author OMOP-specific models, entities, and relationships. Do not merely relabel existing artifacts. |
| Setup pipeline and organizer tools | Useful patterns, but the pipeline references the five AMC notebooks and tooling assumes the AMC model contract. | Rewire to the HDAA dependency graph, parameterize target bindings, and adapt verification to the new schemas and artifacts. |
| Participant guidance, site publishing, coaching and recovery patterns | Good teaching scaffolding. | Rewrite scenarios and prompts; change order to Notebook -> Semantic Model -> Data Agent -> Report. Provide actual starter and recovery artifacts, not only instructions for creating them. |

Synthea `imaging_studies.csv` provides imaging metadata; it is not a ready-made
collection of DICOM image files. No OMOP conversion or DICOM file-ingestion
implementation was found in the five AMC notebook sources.

## Decision register

Updated October 19, 2026, following the initial environment/access review.
Decisions below supersede conflicting recommendations in the original backlog;
unresolved delivery details remain pending.

| ID | Status | Decision / direction | Implementation implication |
|---|---|---|---|
| D01 | Confirmed | Shared read-only data foundation plus one writable Fabric workspace per participant. | Provision and permission individual workspaces; isolate learner outputs and keep shared sources read-only. Validate cross-workspace notebook, model, agent and report access. Size provisioning and concurrency for participants, not just teams. |
| D02 | Confirmed | Dedicated workshop accounts in the hosting tenant for Fabric access. | Assign licenses/permissions and test MFA/first sign-in before the event. This does not establish GitHub accounts or GitHub Copilot entitlements. |
| D03 | Confirmed | Private build repository; publish approved participant materials separately. | Keep build/organizer assets private. Select the participant publication channel and access controls before release; exclude credentials, tenant-specific bindings and restricted source assets. |
| D04 | Confirmed | Keep all four guided capability labs Fabric-native, then add a short GitHub Copilot bridge before the open hack. | The sequence is Notebook -> Semantic Model -> Data Agent -> Report -> GitHub Copilot bridge -> open hack. Move GitHub/Codespaces readiness out of the first Fabric lab's prerequisites, but verify it before the bridge. Finalize bridge duration and a browser-based hands-on exercise; Codespaces remains a proposed implementation, not a confirmed requirement. |
| D05 | Confirmed | Individual labs; each hack team collaborates in one designated participant workspace. | Grant only the relevant teammates the required access to that workspace. Keep other individual workspaces private; shared source data stays read-only. Define which participant owns the hack artifacts and how they are retained/exported before workshop-account cleanup. |
| D06 | Intended approach; policy/readiness pending | Organizers provide GitHub access and GitHub Copilot licensing. | Validate the organization/identity model, account policies, license assignment, permitted Copilot tools, Codespaces entitlement/billing if used, and authentication using the actual participant path. Do not assume Fabric accounts or a shared Copilot identity satisfy GitHub access/licensing. |
| D07 | Confirmed | Use HDAA, correcting HDDA references in new workshop materials. | The source document's existing filename remains unchanged; its spelling is not the naming standard for this build. |
| D08 | Confirmed | November 9 ends at 4:00 PM Central. | Fit the GitHub bridge and feasible team readouts inside the existing day; do not assume an extra hour. Final timing allocation is pending. |
| D09 | Confirmed planning target | Approximately 50 participants; design for a maximum of 100. | Provision individual workspaces/accounts and validate realistic load against the maximum. This is a planning target, not a confirmed registration count. |
| D10 | Confirmed | Start with OMOP and the four guided labs. Decide DICOM and ontology inclusion after feasibility checks. | Keep DICOM/ontology feasibility work early, but do not block the initial core build on their implementation. Draft Lab 1 around OMOP/cohort work with imaging deferred; record an explicit include/defer decision before finalizing related labs and hack topics. |
| D11 | Confirmed | Build/test in a temporary environment; redeploy into the HDAA environment shortly before the conference. | Test deployment portability before the event cutover, and repeat readiness checks in HDAA. A successful temporary-tenant run does not establish HDAA tenant settings, licensing, permissions or capacity readiness. |
| D12 | Confirmed Oct 19 | Use Synthea 3.3.0 for the HDAA compatibility spike with the upstream OHDSI ETL-Synthea converter, targeting OMOP 5.4. | Fresh 100-patient exports match all 18 upstream source schemas; leave AMC's 3.4.0 workshop unchanged. Fabric R + Fabric SQL database compatibility passed. The merged vocabulary passes the local diabetes/HbA1c mapping gate, including units and relevant hierarchy checks. Broader mapping exceptions remain explicit; clinical ETL/publication are not yet proven. Apply D13's training-only, no-redistribution scope. |
| D13 | Confirmed Oct 19 | Vocabulary use is for workshop training only; vocabularies will not be redistributed. | Keep vocabulary archives/table extracts out of published repositories and participant download packages. Acquire the needed Athena export and follow the selected vocabularies' terms for the hosted training use. Do not make redistribution approval a build prerequisite; reassess only if the delivery scope changes. |
| D14 | Confirmed | Deployment must start from Git sync followed by one Fabric bootstrap pipeline run in a new tenant. | Deliver Git-managed artifacts, externalized environment configuration, runtime target discovery/rebinding, prerequisite checks, and safe reruns. No dependence on this development computer or manual notebook runs. Licensed vocabulary and tenant authorization remain documented prerequisites; prove the full path in a clean target before sign-off. |

Immediate decisions are recorded. Remaining implementation gates are the
hosting environment's readiness, GitHub provisioning/licensing policy,
the participant publication channel, browser tooling for the bridge,
bridge/readout timing, and DICOM/ontology feasibility. T01 has an agreed
baseline but is not fully closed until those delivery details have owners
and decision dates.

## Proposed review backlog

Dates below follow the source milestones except where an earlier gate is
explicitly recommended. Dependencies describe prerequisites for completion;
drafting and exploration can overlap.

| ID | Task and deliverable | Basis | Proposed owner | Target | Depends on | Acceptance / review criterion |
|---|---|---|---|---|---|---|
| T01 | Maintain the confirmed decision baseline D01-D14 and close remaining delivery details: publication channel, GitHub policy/access, browser tooling and agenda allocation. | Plan sections 1, 3.5, Appendix G; user decisions | Technical lead + logistics/domain leads; environment lead for repository access | Oct 20 | None | Apply shared read-only data plus individual writable workspaces, dedicated Fabric accounts, a private build repository and separately published participant materials. Preserve the Git-sync/one-pipeline deployment contract. Track unresolved details with owners and decision dates. |
| T02 | Run early tenant and participant-path feasibility checks: capacity/region, licenses, guest access, Copilot, data agent, ontology, report authoring and image-to-report. Record supported paths and fallbacks. | Plan sections 3.4-3.5, 4; recommended earlier timing | Technical lead + Codespaces lead | Oct 20-21; final sign-off Nov 2 | None | A least-privileged participant can execute each required capability without local installs/admin rights. Preview or unsupported capabilities have a teachable fallback. Do not wait until Nov 2 to discover a blocker. |
| T03 | Prove the Synthea 3.3.0 -> OMOP 5.4 vertical slice using upstream OHDSI ETL-Synthea, per D12. Build on the validated Fabric R + Fabric SQL database runtime and acquired vocabulary ZIP; pin exporter settings, convert a small population and publish validated outputs into Delta. | Plan section 3.2; user decisions D12-D13; live runtime proof Oct 19 | Technical lead | Oct 20-21 | None | Actual person, visit, condition, measurement and vocabulary tables support the diabetes query in Fabric. Validate fresh 3.3.0 exports, vocabulary coverage, conversion and publication/rebinding; leave the AMC workshop unchanged. Runtime package loading, SQL authentication, DDL/DML and upstream source/CDM schema creation passed; these do not establish clinical conversion correctness. Vocabulary redistribution is out of scope. |
| T04 | Establish the HDAA source layout and reusable notebook contract. Separate reusable generation/staging from HDAA OMOP, DICOM and teaching assets; create neutral configuration and HDAA values. | User request; plan section 3.5 | Technical lead | Oct 21-23 | T01, T03 | No AMC/CMS dependency in the core HDAA path. Names, locations, population, seeds, simulation date, versions and relevant exporter/module settings are configured and recorded. Add periodic Markdown navigation explaining decisions and alternatives; keep trivial definitions together. |
| T05 | Deliver October 22 orientation materials: terminology crosswalk, broad Fabric capability overview, selected solution architecture, lab sequence, access instructions and an honest environment tour. | Plan Appendices A, D, F | Content/logistics leads + technical lead | Crosswalk Oct 21; session Oct 22 | T01, T02 | Ready for the first pre-session. Explicitly distinguish available demonstration assets from work still being built; repeat login checks at the Nov 2 pre-session. |
| T06 | Build and validate the full synthetic OMOP dataset and vocabulary subset, with a reproducible release manifest and data dictionary. Start near 2,500 patients and measure actual cohort coverage. | Plan section 3.2, Appendix F; user decision D13 | Technical lead | Oct 23 | T03, T04 | Required clinical/vocabulary tables exist; keys, dates, observation periods, concept mapping and zero/unmapped rates are checked. Diabetes/HbA1c, readmission and selected open-hack queries have sufficient data. Follow applicable vocabulary terms for hosted training use; exclude vocabulary archives/table extracts from published repositories and participant download packages. Redistribution approval is not a prerequisite under D13. |
| T07 | First assess DICOM feasibility and obtain an include/defer decision; if approved, build acquisition/generation, privacy validation, deterministic synthetic linkage and the documented imaging extension. | Plan section 3.3; user scope decision D10; recommended stronger privacy gate | Technical lead | Feasibility early; proposed implementation Oct 26 if approved | Feasibility: T03; implementation: T04, T06 and inclusion approval | Prefer fully synthetic DICOM. Otherwise approve each source/license and inspect identifying standard/private tags, nested sequences, file metadata and burned-in image text, not only obvious headers. Maintain valid UID references when remapping and consistent date shifts. Every study resolves to a synthetic person and valid visit/procedure, with provenance labeling the association as simulated. |
| T08 | Publish HDAA Gold tables and shared KPI definitions. Include conformed dates, a diabetes cohort, latest-HbA1c logic and readmission/LOS inputs; establish participant-local writable outputs. Add imaging metadata only if approved. | Plan sections 3.1, 4.1-4.2; user decisions D01, D10; recommended KPI contract | Technical lead + domain reviewers | Core Oct 23; optional imaging integration Oct 27 | T06; approved T07 for optional imaging | Define fact grain, age/as-of date, qualifying conditions, units, measurement window, missing-result denominator, visit types, readmission eligibility and follow-up. Curated outputs reconcile to OMOP. Publish only a coherent validated build; shared data cannot be overwritten by participant notebooks. |
| T09 | Deliver the Git-synced bootstrap pipeline, target discovery/rebinding and validation automation. Provision permissions/shortcuts where authorized, smoke tests, reset and teardown with explicit team scope. | Plan section 3.5; user decision D14 | Technical lead + Codespaces lead | Initial Oct 23; complete Oct 30 | T02, T04, T08 | Meet the deployment contract above: after documented tenant prerequisites, Git sync and one pipeline run start setup without source edits, local tools or manual notebook runs. Prove a second clean deployment and a safe rerun. Lakehouses are schema-enabled; connections resolve; SQL-endpoint lag is handled by bounded readiness checks. Provision/reset/teardown paths are each rehearsed, with shared-source data protected from team reset. |
| T10 | First assess native ontology feasibility and obtain an include/defer decision; if approved, build OMOP entities, real join paths and concept hierarchies. Add imaging relationships only if DICOM is also approved. | Plan section 3.4; user scope decision D10 | Technical lead + domain reviewers | Feasibility early; proposed implementation Oct 28 if approved | Feasibility: T02; implementation: T08 and inclusion approval | Every binding resolves to the correct Gold key/grain. Clinical relationships are evidence-backed: temporal coexistence of a condition and drug must not be labeled proof of treatment. A semantic model/ER reference may teach relationships without claiming equivalent native graph functionality. Core labs must continue if ontology is deferred. |
| T11 | Author Lab 1 starter, solution, prompts and success checks: use Copilot in Fabric to explore OMOP, construct the adult T2D cohort and inspect HbA1c. Add DICOM linkage only after approval. | Plan section 4.1; user decisions D01, D04, D10 | Technical lead | Draft Oct 23; integrated Oct 27 | T08; approved T07 for optional imaging exercise | Fits 5-minute demo + 25-minute hands-on; validates cohort counts and units, deterministic latest-measurement selection and a participant-local Delta output. No GitHub prerequisite. If imaging is included, validate one study linkage; otherwise omit the imaging exercise rather than imply it is implemented. |
| T12 | Author Lab 2 and the reference Direct Lake semantic model, with relationships, five requested measures and AI-ready metadata. | Plan section 4.2 | Technical lead + domain reviewers | Draft Oct 23; complete Oct 28 | T08, T11 | Patient Count, Encounter Count, 30-Day Readmission Rate, HbA1c Control and Average LOS match independent reference queries. Test missing labs, overlapping/same-day visits and inadequate follow-up. Avoid ambiguous fact-to-fact filters. Keep model authoring browser-only. |
| T13 | Author Lab 3 and a reference data agent: supported sources, KPI source preference, glossary/instructions, examples and a fixed question set with expected answers. | Plan section 4.3, Appendix C | Technical lead | Draft Oct 23; complete Oct 29 | T02, T12; T10 for ontology stretch | The four planned questions reconcile to curated queries/measures. Include time-period clarity, aggregate-only answers and out-of-scope refusal. Verify the actual query-inspection and publishing experience; ontology, Teams and other integrations remain optional unless demonstrated. |
| T14 | Author Lab 4 and a reference report: prompt-generated page, three matching KPI cards, slicers, reusable dashboard sketch/image and manual-layout fallback. | Plan section 4.4 | Technical lead | Draft Oct 23; complete Oct 29 | T02, T12 | A participant can save/publish in the browser. Values match the model. Image-to-report is taught only if tested in the event tenant; otherwise use the image as a visual specification for supported prompts/manual construction. Lab 4 does not require successful completion of Lab 3. |
| T15 | Produce open-hack topic briefs, starter queries/notebooks and bounded example projects for the six proposed topic areas; gate optional sepsis/ED work on evidence. | Plan section 5.3 | Domain leads + technical/Codespaces leads | Topics Oct 28; starters Oct 30 | T06, T08; T07 for imaging topic | Each brief identifies available tables, supported questions, a minimal demo and at least two lab artifacts. Do not promise incidental-finding detection, drug-interaction knowledge, sepsis timing or authentic CMS ratings when the needed data/definitions are absent. Narrow the question or add a separately labeled, validated supplement. |
| T16 | Complete staged participant delivery and recovery: Fabric-first login, later GitHub/Copilot onboarding, approved guidance publishing and per-lab continuation artifacts. If Codespaces is selected, add setup/prebuild and billing validation. | Plan sections 3.5, 4, Appendix E; user decisions D01-D06 | Environment lead + technical lead | Three clean participant-path rehearsals by Oct 30 | T02, T09, T11-T14 | Three independent participant-path rehearsals pass the Fabric smoke test without GitHub as an initial prerequisite, then validate GitHub/Copilot access for the bridge. Apply the under-3-minute Codespace target if that tool is selected. Recover from any failed lab within the coach's five-minute escalation window using a tested solution access/copy path. |
| T17 | Complete the facilitator package: phased architecture/capability teaching, demos and presenter notes, coach guide, assignments, surveys, QR links and a feasible readout schedule. Incorporate August/Inova after-action evidence if supplied. | Plan sections 2, 5, Appendices D-F | Technical, logistics, domain and Codespaces leads | After-action review Oct 23; package/roster Nov 2 | T01, T05, T11-T16 | Customer-facing content and presenter guidance are separated. Each demo has key points and recovery instructions. Team count and readout length fit the confirmed end time; access and room checklists have owners. Retrieve actual prior feedback rather than inferring it from source files. |
| T18 | Rehearse, fix blockers, freeze the release and operate the event. Include realistic concurrent load, a fresh participant account, failed-lab recovery and cleanup ownership. | Plan Appendix F; recommended release gate | Whole delivery team | Full dry run Nov 4; proposed freeze Nov 6; event Nov 9 | T09, approved T10 scope, T11-T17, T19 | All four labs, the GitHub bridge, hack and readouts fit a 4 PM finish. Validate up to 100 participants. Queries meet the approximate 10-second target after accounting for session startup. Reference counts agree across notebook/model/agent/report; reset/recovery works. Freeze source/data versions and approve the go/no-go checklist before Nov 9. |
| T19 | Build a short GitHub Copilot bridge after the four Fabric-native labs and before the open hack. Select a browser-based tool path and bounded exercise using workshop code and the learner's existing artifacts. | User decisions D04, D06 | Technical lead + environment lead | Draft Oct 23; complete Oct 30 | T02, T04; final integration T11-T14, T16 | Organizer-provided access/licensing is verified. Participants understand when to use Fabric Copilot versus GitHub Copilot, complete one executable code task, and carry that pattern into the hack. Do not assume automated report or agent authoring is supported. Fit an explicitly agreed duration inside the 4 PM agenda. |

## Decisions and gaps to address first

1. **Treat October 23 as a high-risk integration milestone.** The plan asks for
   validated OMOP and draft labs four days from this review. First prove ETL
   compatibility and vocabulary availability; do not spend those days renaming
   the AMC pipeline. October 22 orientation needs its own earlier deliverable.
2. **Naming confirmed.** Use HDAA and correct HDDA references in new materials
   (D07). Retain the original source filename for traceability.
3. **Workspace topology confirmed; validate the access paths.** Use a shared
   read-only data foundation plus one writable workspace per participant
   (D01), rather than the initially recommended team workspaces. Each learner
   needs writable tables for Lab 1, and access must work across notebooks,
   models, agents and reports. For the open hack, each team collaborates in one
   designated participant workspace (D05).
4. **Correct the OMOP contract against the chosen v5.4 DDL.** Appendix B lists
   `care_site_id` on `person`; do not implement that as a standard OMOP field.
   Model care-site affiliation through visits or an explicitly documented
   derived relationship. Label `image_occurrence` as an imaging extension and
   pin its actual schema/grain rather than assuming it is a core OMOP table.
5. **Clarify KPI scope.** A diabetes cohort table alone does not establish
   general readmission or LOS validation. Specify whether those KPIs apply to
   all patients or the diabetes cohort and prepare independent reference
   queries. Label workshop definitions as educational, not validated CMS
   quality-measure implementations.
6. **Clarify time-dependent questions.** Fixed simulation dates make generation
   reproducible, but prompts such as "last year" need an explicit analytical
   as-of date consistent with those dates.
7. **Resolve feature-dependent commitments early.** Ontology availability and
   direct agent use, query inspection, model authoring and dashboard-from-image
   are not established by the local AMC files. Verify current support in the
   actual tenant and browser-only path before making them required outcomes.
8. **Apply the vocabulary-use scope and resolve imaging rights.** D13 confirms
   training-only vocabulary use without redistribution. Obtain the needed
   Athena export and follow its applicable use terms; do not add a separate
   redistribution-approval gate. Appendix G's repository-visibility row contains copied
   DICOM-license text; record the real repository-access decision separately.
9. **Keep synthetic imaging associations honest.** Randomly assigning an image
   to a synthetic patient is a demonstration linkage, not clinical ground
   truth. Added procedures and dates require valid concepts, referential
   integrity and explicit provenance; source privacy checks must occur locally
   before external tooling sees any file content.
10. **Make readouts fit the room.** Fifty attendees in teams of 4-6 imply roughly
    9-12 teams; 100 imply 17-25. At 3-4 minutes each, the planned 35-minute slot
    cannot reliably accommodate every team, especially with transitions.
    With a confirmed 4 PM finish and a planning maximum of 100 participants,
    choose representative demos, parallel readouts or reallocate existing
    agenda time. Also reserve time for the new GitHub Copilot bridge.

## Suggested approval boundaries

- **Approve first:** T01-T03 and the October 22 orientation scope. These resolve
  the main feasibility and delivery risks without committing to a large rewrite.
- **Core build after the feasibility gate:** generalize generation/staging,
  build OMOP/vocabulary/Gold, then complete the semantic model, four Fabric-native
  lab starter/solution pairs and the GitHub Copilot bridge. DICOM/ontology
  implementation requires an explicit feasibility-based inclusion decision.
- **Parallel delivery lane:** participant identity/Codespaces, workspace
  provisioning, guidance and recovery. Start with Fabric access, then introduce
  GitHub Copilot after the labs. This must progress alongside data work.
- **Optional unless explicitly promoted:** authoritative CMS ingestion/scorecards,
  image-derived findings, advanced drug-interaction or sepsis scenarios,
  ontology-dependent agent features and additional agent orchestration.
- **Not proposed:** changing the AMC workshop, copying its tenant bindings,
  ingesting real patient data, or creating a shared package/repository before
  there is an agreed maintenance need.

Critical dependency chain: compatibility/vocabulary proof -> validated OMOP ->
Gold/KPI contract -> reference semantic model -> agent/report and recovery ->
GitHub Copilot bridge -> full participant rehearsal. If approved after their
early feasibility gates, DICOM and ontology must be integrated and rehearsed
before release; deferring them must not block the confirmed core.

## Feasibility assessment - October 19, 2026

### Workspace-local Azure authentication

Use `.\tools\workshop-az.ps1` from this workspace or a subdirectory for all
workshop Azure CLI calls. The helper sets `AZURE_CONFIG_DIR` to this workspace's
`.local\azure`, disables broker authentication for its process, and restores
the calling environment afterward. `.local` is excluded by `.gitignore`;
never publish, synchronize or copy its token cache into participant materials.
Plain `az` commands do not automatically use this local cache.

Target-tenant sign-in through this helper succeeded. The live checks below
used that local profile, not the normal Azure CLI profile.

```powershell
.\tools\workshop-az.ps1 login --tenant 5d1bfe1d-a391-45a0-b2de-dcc1aea55e54 --allow-no-subscriptions --use-device-code --output none
.\tools\workshop-az.ps1 account show --query tenantId --output tsv
```

This separates the workshop CLI profile from the normal user profile; it is
not a security boundary or directory-restricted Entra credential. Anyone with
access to the cache can potentially use its credentials elsewhere. Keep the
workspace on trusted local storage. This helper does not isolate Fabric CLI,
VS Code or browser sessions; those have separate authentication state.

### Current verdict

**Conditionally feasible, not yet demonstrated end to end.** Current primary
documentation supports the four Fabric-native lab capabilities and a later
GitHub Copilot bridge. D12 resolves the generator-version decision: use fresh
Synthea 3.3.0 exports for the upstream converter, without changing AMC's 3.4.0
pin. A fixed-seed, 100-patient sample now matches all 18 upstream source schemas
and includes diabetes/HbA1c coverage. The initial missing-CVX issue is resolved:
the original Athena export and a matching CVX supplement were merged into nine
local loader tables with no shared-record conflicts. A subsequent full local
mapping review passed the diabetes/HbA1c gate: all 2,300 HbA1c source rows have
eligible measurement and unit mappings, and the type 2 diabetes code maps to
a valid standard condition target. No missing active-map targets were found
for candidate source concepts, and no missing ancestors were found for eligible
event targets. Broader mapping and unit exceptions remain; proceed toward a
measured baseline conversion, not a claim of complete clinical coverage.
The organizer runtime is now proven for package loading,
authenticated SQL access, technical DDL/DML and upstream Synthea/OMOP schema
creation entirely in Fabric. Actual clinical conversion, vocabulary coverage
and publication into the workshop lakehouse remain to be validated.

The authorized temporary workspace is accessible through the isolated login.
A disposable technical probe successfully created a schema-enabled lakehouse,
deployed and executed a notebook, validated Delta reads/writes and joins, and
created an empty data-agent item. All probe items were subsequently removed;
a complete workspace listing verified zero remaining items. No permissions,
licenses or tenant settings were changed. Those disposable probes used no
clinical or business rows; subsequent local sample/vocabulary processing exposes
only aggregates and technical metadata.

The active F8 capacity is sufficient to establish this small technical path,
not evidence of capacity for 50-100 learners. Current-operator license metadata
showed only a successful `BI_AZURE_P0` plan among BI/Fabric matches; Power BI
authoring entitlement remains unverified.

### Evidence and status

| Area | Status | Verified evidence / remaining gate |
|---|---|---|
| Synthea -> OMOP v5.4 | HDAA 3.3.0 path approved; clinical conversion pending | D12 selects fresh Synthea 3.3.0 exports. OHDSI ETL-Synthea commit `9ee6eb1b933c70af7b80711332aa92327af1f7c5` supports CDM 5.4 and explicitly accepts Synthea through 3.3.0. Its version guards reject a 3.4.0 setting; this is not proof that 3.4.0 files are fundamentally incompatible. AMC remains on 3.4.0. Runtime compatibility passed; real 3.3.0 conversion still requires validation. |
| Converter execution | Fabric R + Fabric SQL database runtime proof passed | Actual SparkR kernel loaded the pinned OHDSI stack. Native DatabaseConnector/JDBC authenticated using runtime Entra tokens, inserted and aggregated technical data, and executed upstream functions creating 18 Synthea 3.3.0 source tables and 39 OMOP 5.4 tables. Requires the documented session bootstrap and token callback below; default latest-package installation was not compatible. No local R/container or separate Azure environment was used. Clinical ETL and Delta publication remain unproven. |
| Vocabulary | Merge and core scenario mapping gate passed; broader exceptions documented | Nine combined tables contain 6,475,735 concepts including 289 CVX concepts. A full merged-graph review found no missing active-map targets for candidate source concepts or missing ancestors of eligible event targets. All 2,300 HbA1c rows have measurement/unit mappings; the type 2 diabetes code has a valid condition mapping. Existing global reference gaps remain, as do broader mapping exceptions including 133 immunization source rows. These are eligibility checks, not executed OMOP results. D13 remains training-only without redistribution. |
| Small source population | Generated locally; upstream CSV schemas passed | Fixed-seed Synthea 3.3.0 sample contains 100 patients, 14 with type 2 diabetes and HbA1c observations, and 2,300 numeric HbA1c observations. All 18 exports match the pinned converter's source columns. These are source-data counts, not validated OMOP cohort results. No clinical/vocabulary rows have been uploaded during this preparation. |
| Lab 1: notebooks/cohorts | Spark/Delta technical probe passed; clinical/Copilot proof pending | An API-deployed notebook ran successfully against a schema-enabled lakehouse. Technical assertions verified 10 fact rows, 2 dimension rows, 10 joined rows, 10 distinct event keys and an amount sum of 90 after Delta reload. This generated range data proves neither OMOP conversion nor notebook Copilot. Real cohort counts, mapping quality, HbA1c coverage and execution time remain untested. |
| Lab 2: semantic model | Documented browser authoring path; live proof pending | Power BI supports editing relationships, measures and metadata in the service. Copilot in web modeling is preview. Manual model editing is a fallback, not proof that every Copilot operation is available. The web-modeling Copilot cannot currently set "prep data for AI"; teach that configuration through its supported UI. |
| Lab 3: data agent | Empty item creation passed; grounded answers/UI pending | An empty data-agent item was created successfully in the temporary workspace, then deleted. No source binding, published agent, grounded answer or participant experience was tested. Current documentation identifies data agents as GA, with paid F2+/P1+ prerequisites and up to five sources. Example question/query pairs are currently not supported for semantic-model sources: put SQL examples on lakehouse sources and KPI context in agent/model metadata. |
| Lab 4: reports | Prompt-based browser path documented; live proof pending | Report Copilot supports creating/editing pages in the service. Current guidance requires the model Q&A feature switch on and says models with implicit measures disabled are unsupported. It also says styling/formatting changes are unsupported; do not promise faithful dashboard-image reproduction. Image-to-report remains unverified, not proven impossible. |
| Participant licenses | Explicit requirement identified; operator authoring entitlement unverified | Current-operator license metadata returned only `BI_AZURE_P0` with successful provisioning among BI/Fabric matches; no Pro/PPU entitlement was established by this check. Every participant who authors semantic models/reports needs Pro/PPU or a qualifying individual trial. F64+ free-viewer rights do not license authors. Paid F2+ is a Copilot eligibility minimum, not sizing guidance for 50-100 learners. Trial capacity does not satisfy Power BI Copilot prerequisites. |
| Individual workspaces + shared data | Supported architectural pattern; permission proof pending | OneLake shortcuts expose shared Delta tables to Spark, SQL and Analysis Services. Proposed pattern: schema-enabled participant lakehouse, shared-source shortcuts, and separate local writable cohort outputs. A Direct Lake-on-SQL model has a single-source constraint; co-locate the shortcut tables/local outputs in that participant lakehouse, or explicitly validate the multi-source Direct Lake-on-OneLake alternative. |
| GitHub Copilot bridge | Reusable scaffold exists; participant entitlement/sign-in pending | `softcraftsman/fabric_workshop_codespace` commit `53ca235aad034a55ecda7def6a02c2fe90f30c1e` contains the browser devcontainer, Fabric tooling, Copilot extension/CLI and guardrails. The Devcontainer workflow succeeded on Oct 19. This is build evidence, not a participant acceptance test or proof of Copilot licenses/billing. |
| Bridge exercise/tool limits | Scope constraint identified | Power BI Authoring MCP supports semantic-model operations, not report-page editing. A hosted preview endpoint is documented and requires a tenant switch. Choose one tested path; do not register overlapping local/hosted tools by default. A notebook-code extension is a lower-dependency bridge candidate than promising automated report construction. |
| DICOM | Technically plausible; optional and not executed | pydicom supports DICOM metadata handling; no pydicom runtime was installed/tested and no image source was approved. A fully synthetic study can demonstrate file/metadata linkage without claiming real clinical image findings. Preserve the include/defer decision until that minimal path is proven. |
| Ontology | Current preview path documented; optional and not executed | The October 16 Microsoft overview describes a new default ontology experience and retirement of the old experience on Jan 31, 2027. Reusing AMC ontology definitions needs a format/experience compatibility check. Graph instance materialization is optional, not an automatic property of every ontology. |
| Redeployment | Item creation/execution mechanics passed; full portability unproven | Schema-enabled lakehouse creation, notebook definition deployment/execution and empty data-agent creation worked in the temporary target. This does not prove migration of the finished workshop, semantic model/report definitions or agent grounding. Recreate data/files and rebind environment IDs/connections; item definitions alone do not transfer the dataset. Prove a clean second deployment before HDAA cutover. |
| Temporary Fabric target | Isolated authentication and technical execution passed | Tenant `5d1bfe1d-a391-45a0-b2de-dcc1aea55e54`; workspace `889616ff-9c17-4f40-bd7d-6ab2ba9671cd` (`hdaa`). Assigned capacity `fuusnc` is Active, F8, North Central US. Workspace role assignments showed one Admin assignment; no participant-equivalent identity was tested. Initial authentication failures were superseded by successful local-profile sign-in. |
| Tenant feature settings | Relevant switches enabled; effective participant applicability unproven | Returned settings enabled `EnableAOAI`, `EnableOpenAISubprocessor`, `WebModelingTenantSwitch`, `PowerBIMCP`, `OntologyPreview` and `UseDatasetsAcrossWorkspaces`. Security-group list fields were omitted, so enabled values do not prove every learner is included. Cross-region AI processing/storage switches were false; the US capacity location does not establish a need to enable them. No settings were changed. |

### Temporary-target technical probe

The October 19 probe used only newly generated technical range data. It created
uniquely named `HDAA_Feasibility_*` items in the authorized workspace and
validated schema support (`defaultSchema = dbo`), persisted Delta tables,
key uniqueness, joins and aggregate results. Spark reported version
`4.1.1.5.5.20260930.238388267`. Notebook deployment and execution used Fabric
APIs; the result was retrieved from the probe's own OneLake JSON file.

An initial notebook-creation attempt exposed a regional operation URL. The
retry polled the corresponding canonical Fabric API path instead of forwarding
credentials to the alternate host. The first attempt's notebook was removed
by exact ID/name before retrying.

Cleanup deleted the notebook, data agent and lakehouse. The lakehouse's
auto-generated SQL analytics endpoint shared its display name and did not
support direct deletion; deleting its parent removed it. A final complete
workspace listing verified zero remaining items. Future cleanup must distinguish
item types, not identify created items by display name alone.

This is a technical platform proof only. Semantic-model/report authoring,
browser Copilot, grounded agent responses, participant permissions,
cross-workspace shortcuts, OMOP conversion and concurrency remain open gates.

### Selected build path - D12

| Option | Benefit | Cost / limitation | Recommendation |
|---|---|---|---|
| Use upstream OHDSI ETL with an HDAA-only Synthea 3.3.0 pin, then publish validated OMOP outputs to Fabric Delta | Uses the converter's explicit supported version and existing mapping implementation. Keeps participants focused on Fabric rather than setup. | Requires an organizer R/database build environment, a pinned dependency stack and an acquired vocabulary export for training use under D13. Must adapt the AMC staging contract for that exporter; changing only the version string is insufficient. | Selected by D12 for the first compatibility spike. Keep the AMC 3.4.0 workshop unchanged. Approve the build runtime before provisioning it. |
| Retain Synthea 3.4.0 and implement/reconcile a Fabric-native OMOP mapping path | Better long-term alignment with a reusable Fabric-native notebook foundation. | Larger implementation/validation scope; cannot claim upstream compatibility by relabeling 3.4.0 as 3.3.0. Need verified concepts/domains, visit rollups, keys, eras and data-quality gates. | Valid alternative if Fabric-native regeneration is a firm requirement; not an assumed quick fix for the Oct 23 milestone. |

The user approved the 3.3.0/upstream-converter compatibility spike on October 19.
No new R/database infrastructure is approved by that decision; D13 separately
excludes vocabulary redistribution. The original requirement is that learners start from prepared
data; it does not require them to execute conversion during the workshop.

#### Fabric-hosted runtime - live compatibility proof passed

The user rejected a local-container or separate Azure-environment approach and
authorized live R compatibility validation. Disposable probes completed on
October 19 local time (October 20 UTC) in the existing F8 test workspace.
Use a **Fabric R notebook + Fabric SQL database** as the proven runtime path
for the next clinical conversion experiment. The SQL database is the writable
relational engine, not the lakehouse's read-only SQL analytics endpoint.

| Check | Live result |
|---|---|
| R runtime | R 4.5.2 in a SparkR notebook; Spark `4.1.1.5.5.20260930.238388267`; Java `21.0.12.1`. |
| OHDSI package loading | `SqlRender`, `DatabaseConnector`, `CommonDataModel` and `ETLSyntheaBuilder` all loaded successfully in the actual SparkR kernel, not only an external R process. |
| SQL generation | SQL Server rendering passed; the actual converter generated OMOP 5.4 DDL, primary-key, constraint and index scripts. |
| Entra authentication | Native OHDSI DatabaseConnector connected to the newly created Fabric SQL database using NotebookUtils runtime tokens and a Microsoft JDBC token callback. |
| Technical SQL execution | Created schemas/tables, inserted 10 generated technical rows through `insertTable`, and executed a rendered rollup yielding 2 groups and a total of 90. |
| Upstream schema execution | Unmodified `CreateSyntheaTables(..., syntheaVersion = "3.3.0")` created 18 source tables; `CreateCDMTables(..., cdmVersion = "5.4")` created 39 CDM tables, including its primary-key step. |
| Scope and cleanup | No vocabulary or clinical rows were loaded. All probe notebooks, lakehouses and SQL databases were deleted; final probe-item checks found none remaining. No tenant settings, permissions or licenses were changed. |

**Required session bootstrap, established by the probes:**

1. Use a session-local R library. Set `JAVA_HOME` to the existing JDK and prepend
   its `lib/server` directory to `LD_LIBRARY_PATH` before invoking the package
   installer through Fabric's existing `Rscript`. The default source install
   of `rJava` otherwise failed its JNI execution check.
2. Install `rJava` from source version `1.0-18` using the supported
   `configure.args = "--disable-jri"` option. The optional Java-to-R embedding
   component failed to link `liblzma`; OHDSI needs R-to-Java calls, which passed
   without that optional component. This avoids machine-wide library changes.
3. Pin DatabaseConnector to `7.1.0`, commit
   `68ef37d156daa729b9539d500aa4475a831e1a22`. Version 8.0.0 installed successfully
   in a fresh Rscript but could not load in the SparkR kernel because Fabric
   had already loaded `dbplyr` 2.5.1 and the newer connector requires >= 2.6.0.
   Do not attempt to unload Fabric's active namespaces to force an upgrade.
4. Tested accompanying versions: SqlRender `1.19.7`; CommonDataModel `1.1.0`
   at commit `f6d2738a40af64a8c0dddf23d56680ac29edb52f`; ETLSyntheaBuilder `2.1`
   at commit `9ee6eb1b933c70af7b80711332aa92327af1f7c5`; Microsoft SQL Server
   JDBC driver `12.10.0.jre11`. Point DatabaseConnector explicitly at the driver
   directory. In the existing SparkR process, load `libjvm.so` before importing
   the newly installed packages.
5. Use the native DatabaseConnector JDBC path with the driver's supported
   `accessTokenCallbackClass` extension. The probe compiled a small Java
   callback in the notebook session; R refreshed its in-memory token through
   `notebookutils.credentials.getToken("https://database.windows.net/")` before
   connections. Tokens were not placed in notebook definitions, URLs or result
   files and were cleared from the callback at completion. No app registration,
   client secret or additional interactive login was required.

A rejected DBI/RJDBC alternative authenticated but failed non-query SQL
execution (`CREATE SCHEMA` expected a result set through that interface).
The successful native JDBC route avoided this incompatibility without
modifying the OHDSI converter or replacing its SQL execution functions.

Technical results are in ignored local files
`.local\fabric-r-compatibility.json` and
`.local\fabric-r-sql-compatibility.json`; diagnostic reports from earlier
attempts are retained separately. The original SQL schema probe remains under
`.local\fabric-r-validation-source`. The reusable loading runner, pinned
R installer and Java token callback were promoted to `tools` during the
October 20 loading work; they are organizer tooling, not participant delivery.

**Remaining gates:** load the actual vocabulary and Synthea 3.3.0 exports;
execute mapping/event transformations; check clinical coverage, units, keys
and dates; then publish validated outputs to the schema-enabled lakehouse.
Database replication into OneLake does not by itself prove the final
publication/shortcut contract. Full environment/dependency packaging,
long-running conversion/token refresh behavior, clean-target redeployment,
capacity sizing and the final HDAA tenant runtime still need validation.

#### Athena acquisition guidance

**Acquired October 19:** the user downloaded
`.vocabulary\Athena-Vocabulary-Download.zip` and added `/.vocabulary/` to
`.gitignore`; the existing `/.local/` exclusion remains intact.
The ZIP is 990,052,660 bytes and lists 17 files totaling 4,921,514,665
uncompressed bytes. All nine expected vocabulary table files are at the
archive root and their tab-delimited column headers match the loader schemas.
No vocabulary rows were displayed or uploaded. This initial inspection did not
extract the archive; the later controlled extraction/merge is described below.

The archive SHA-256 is
`12d22054703352aba5fd353d3e393a8cbef40017ae68306828e1bbc895f9c72c`.
Initial inspection metadata is saved in `.local\vocabulary-inspection.json`;
the completed streaming validation is in `.local\vocabulary-validation.json`.
Both files are ignored. The fingerprint identifies this exact artifact, not
clinical mapping completeness.

**Initial export validation completed October 20 UTC: integrity passed,
coverage failed before the CVX supplement was added.**
All 17 files passed CRC verification and all nine table schemas matched.
The concept table contains 6,475,446 rows with no duplicate concept IDs.
All 18 concept IDs found by the conservative converter-literal scan are present;
this scan is not a complete SQL dependency analysis. The three checked
diabetes/HbA1c reference concepts are valid standard concepts with active
`Maps to` relationships.

| Required vocabulary | Concept rows |
|---|---:|
| SNOMED | 1,106,309 |
| LOINC | 287,814 |
| RxNorm | 316,330 |
| UCUM | 1,130 |
| CVX | **0** |
| None | 1 |
| HCPCS, used by a converter fallback | 12,774 |
| ICD10CM, used by a converter fallback | 100,273 |

**Missing-CVX correction completed:** the user downloaded `.vocabulary\cvx.zip`
and explicitly approved extracting and combining the needed CSVs. A new
combined Athena download is not required for this matching pair. Shared release
metadata matched, and the controlled merge rejected no conflicting records.
Do not manually concatenate exports from different releases.
The sample contains 6,075 immunization rows and the upstream drug-exposure SQL
maps these through CVX. Do not drop those records or invent mappings to obtain
a passing conversion.

The archive also has missing-concept references: 274,508 descendant and
75,814 ancestor references in `concept_ancestor`; 98,149 references in each
endpoint column of `concept_relationship`; and 70,618 concept references in
`concept_synonym`. These are per-column reference counts, not distinct missing
concept counts. The included README describes a separate CPT4 import utility
requiring the operator's UMLS API key. It was not run; the reference gaps have
not been proven to be exclusively CPT4-related. These reference counts remain
unchanged after the CVX merge; determine their relevance to the sample before
clinical approval.
No credentials, vocabulary rows or clinical rows were displayed, and no source
data was uploaded.

For future refreshes, register/sign in personally at
[Athena](https://athena.ohdsi.org/); do not share credentials, keys or signed
download links. D13 confirms training-only use without redistribution.
Follow applicable terms for the selected vocabularies and hosted participant
access; training use is not itself a blanket exemption from those terms.
No separate redistribution approval is required by this plan while D13 holds.

Validate the selection against actual Synthea 3.3.0 exports and converter SQL
before finalizing the download: SNOMED, LOINC and RxNorm are central, but unit,
administrative, relationship and hierarchy coverage also matter. Do not assume
those three vocabularies alone are sufficient or that every source needs CPT4.
Follow any vocabulary-specific instructions included with the acquired export.

The inspected loader recognizes `concept.csv`, `vocabulary.csv`,
`concept_ancestor.csv`, `concept_relationship.csv`, `relationship.csv`,
`concept_synonym.csv`, `domain.csv`, `concept_class.csv` and `drug_strength.csv`,
case-insensitively, and defaults to tab delimiters. These are table files, not
nine separate vocabulary selections. Retain the export release/selection
metadata; validate filenames, headers and counts without displaying vocabulary
or clinical rows in Copilot. Keep vocabulary archives and table extracts out
of repositories and participant download packages under D13.

#### Combined vocabulary loader input

`tools\merge_vocabulary_exports.py` extracted and combined exactly the nine
tables recognized by the upstream loader into **`.local\vocabulary-merged`**.
Each output is a tab-delimited CSV with one header. The original archives were
left unchanged, and support utilities and extra tables were not extracted.
The merged files remain excluded from Git by `/.local/`.

The CVX supplement is 13,775,928 bytes, contains 289 CVX concepts and identifies
CVX release `CVX 20260409`. Its SHA-256 is
`c805d46df9be1ea8e7b4aa16cbd8c8c7ff7d960ba2de5d1c6e01aac33543e650`.
The base fingerprint remains the one recorded above. Shared vocabulary release
metadata matched exactly. Matching shared records were deduplicated; differing
records with the same selected natural key would have rejected the merge.
Synonyms and drug strengths have no CDM primary key and use complete-row
deduplication. Existing base records are preserved; this is not a general
base-internal uniqueness check beyond concept IDs.

| Table | Rows added from supplement | Combined rows |
|---|---:|---:|
| CONCEPT | 289 | 6,475,735 |
| VOCABULARY | 1 | 60 |
| CONCEPT_ANCESTOR | 239 | 76,713,652 |
| CONCEPT_RELATIONSHIP | 992 | 39,787,206 |
| RELATIONSHIP | 0 | 724 |
| CONCEPT_SYNONYM | 267 | 2,805,327 |
| DOMAIN | 0 | 50 |
| CONCEPT_CLASS | 0 | 433 |
| DRUG_STRENGTH | 0 | 2,966,568 |

There were **zero conflicting shared records**. The merge checked CRCs while
reading every selected source table and fingerprinted every output.
`.local\vocabulary-merged\merge-manifest.json` records both inputs, output
hashes/counts, matching release metadata and remaining reference gaps.
Require its `merge_status` to be `PASS` before using the directory as
`vocabFileLoc`. Its separate `clinical_readiness = REVIEW_REQUIRED` deliberately
does not claim complete terminology or ETL correctness.

All 16 vaccine codes used by the sample are now present. A supplemental
mapping check applied the pinned converter's actual immunization-branch target
filters: valid standard concepts in the **CVX** vocabulary and **Drug** domain,
not the RxNorm filter used for the separate medication branch. Thirteen codes,
representing 5,942 immunization rows, have matching active mappings in the
supplement; three codes, representing 133 rows, do not. Those source concepts
are valid but non-standard. No mappings were invented and no source records
were removed. Full merged-graph equivalence and actual upstream ETL behavior
still need verification. Safe aggregate reports are in
`.local\cvx-supplement-inspection.json` and `.local\cvx-mapping-review.json`.

To repeat the merge into a new, non-existing output directory:

```powershell
python .\tools\merge_vocabulary_exports.py `
  --base .\.vocabulary\Athena-Vocabulary-Download.zip `
  --supplement .\.vocabulary\cvx.zip `
  --output .\.local\vocabulary-merged-repeat
```

#### Reproducible small source population

`tools\generate_synthea_sample.py` generated the first proof sample under
ignored `.local\synthea-proof-100`. It verifies the recorded SHA-256 of the
official Synthea 3.3.0 JAR, limits Java heap to 3 GiB, captures raw logs locally,
and records file fingerprints, settings, schemas and aggregate coverage.
Patient and clinician seeds are both `20261109`; reference and simulation
end dates are both `2026-10-01`. Assumptions for this initial proof are 100
patients, ages 40-80 and Massachusetts (the generator's default geographic
data, not an event-location decision). Full exported history is retained
with `exporter.years_of_history = 0`; clinical FHIR exports are disabled.
Fixed seeds/dates do not guarantee identical bytes across Java/platform changes.

All 18 CSV exports exactly match the pinned converter's v330 source columns.
The isolated `converter-csv` directory contains only those supported tables,
because the upstream source loader attempts to load every CSV it finds.
The source files total 224,356,912 bytes. The manifest records 100 patients,
23,183 encounters, 12,394 condition rows and 275,918 observation rows.
There are 14 patients with the checked type 2 diabetes source code, all with
HbA1c observations; 70 patients have HbA1c observations overall. All 2,300
HbA1c observations are numeric and have one distinct unit. These aggregates
establish useful source coverage, not final OMOP cohort correctness.
The upstream loader truncates timestamps to dates; sub-day analyses must not
be promised without explicitly addressing that behavior.

To repeat preparation from the workspace root, use a new output directory:

```powershell
python .\tools\generate_synthea_sample.py `
  --jar .\.local\sources\synthea-3.3.0.jar `
  --converter-source .\.local\sources\etl-synthea\ETL-Synthea-9ee6eb1b933c70af7b80711332aa92327af1f7c5 `
  --output .\.local\synthea-proof-repeat

python .\tools\validate_vocabulary.py `
  --archive .\.vocabulary\Athena-Vocabulary-Download.zip `
  --converter-source .\.local\sources\etl-synthea\ETL-Synthea-9ee6eb1b933c70af7b80711332aa92327af1f7c5 `
  --report .\.local\vocabulary-validation.json
```

The vocabulary validator streams the full archive locally; it reports failure
for absent core vocabularies and requires review when concept-reference gaps
remain. Integrity success alone is not coverage success. Before the Fabric
load, select and document a practical loading strategy: the acquired export
is about 4.9 GB uncompressed, while the upstream R vocabulary loader reads
whole tables and uses very large insertion chunks. No vocabulary subset,
alternate loader or silent terminology pruning has been implemented. The
controlled two-export union above is not a terminology subset.

#### Sample mapping review - completed October 20

`tools\review_vocabulary_coverage.py` verified all nine merged-file fingerprints
and the source CSV fingerprints, inspected 39,787,206 merged concept
relationships and 76,713,652 hierarchy rows, and evaluated the selected
Synthea 3.3.0 event-branch filters against the actual sample. The report is
`.local\sample-vocabulary-review.json`. It contains only technical metadata
and aggregates; no row values were emitted or uploaded.

**The diabetes/HbA1c mapping gate passed.** The 14 type 2 diabetes source
condition rows have one matching standard condition target. All 2,300 HbA1c
source observations qualify for measurement mapping and have mapped UCUM
units. All conservatively scanned converter concept literals are present.
Candidate source concepts have no active `Maps to` edges pointing to absent
targets. Eligible event targets have no missing ancestors; drug targets have
no missing ancestors, and no absent descendants were found under the reviewed
diabetes target. The global export gaps therefore do not intersect these
reviewed mapping/hierarchy paths; this is not a blanket claim that the full
export is referentially complete.

| Source table | Source rows | Eligible in reviewed event branches | Not eligible in those branches |
|---|---:|---:|---:|
| Conditions | 12,394 | 12,269 | 125 |
| Observations | 275,918 | 258,820 | 17,098 |
| Procedures | 55,022 | 43,465 | 11,557 |
| Medications | 12,822 | 12,822 | 0 |
| Immunizations | 6,075 | 5,942 | 133 |
| Devices | 338 | 321 | 17 |
| Allergies | 74 | 67 | 7 |

Eligibility is the union of the reviewed branches for each source table, not
a prediction of output row counts. For example, condition source records may
map to either the Condition or Observation domain; procedure source records
may map to Procedure or Measurement. The check follows those actual upstream
filters rather than assuming a one-table-to-one-domain mapping.
Patient/encounter joins, database collation, loader normalization and any
custom `source_to_concept_map` rows were not executed. The planned fresh CDM
has no custom source mappings.

Of 164,337 source observations eligible for Measurement, 127,995 have mapped
units; 157 have no unit string and 36,185 have a non-empty unit without an
eligible mapping. The measurement SQL uses a left join and defaults unmapped
units to concept 0, so these rows are not automatically excluded from
Measurement. Do not present those records as unit-standardized. HbA1c is
unaffected in this sample: its measurement/unit mapping coverage is complete.
One medication code has multiple eligible target concepts, so actual output
counts must also account for legitimate one-to-many terminology mappings.

There are 174 eligible drug target concepts, of which 161 have an RxNorm
Ingredient ancestor. The upstream era SQL explicitly requires such an
ancestor. Vaccine CVX targets must not be assumed to create RxNorm ingredient
eras merely because they qualify for drug exposure. No concepts or mappings
were invented, no source records were edited, and no exceptions were removed.

**Next acceptance boundary:** run the unchanged upstream baseline in Fabric
and reconcile actual outputs against these eligibility counts and preserved
source data. Keep mapping/unit exceptions visible in the build manifest and
quality results; a technically completed conversion is not approval of every
clinical domain for teaching. The data remains synthetic.

#### Loading-path investigation - technical proof passed; full vocabulary scale pending

October 20 implementation: `tools\probe_fabric_sql_loading.py` now deploys
a disposable SQL database, schema-enabled lakehouse and documented notebook
for a 20,000-row technical loading comparison. It reuses the proven pinned
R installer and runtime token callback, now retained under `tools` rather
than only in ignored proof sources. `tools\fabric_sql_loading_probe.R`
checks keys, nullable integers, exact quarter-unit decimals, dates, Unicode,
empty strings and NULLs. `tools\HdaaBulkCopyEvidence.java` records
bulk-copy entry/completion and fallback counts, without retaining general
driver traces or parameters. On failure it can also retain up to eight
bounded, token-redacted SQL exception messages to preserve the server error
that precedes a closed-connection error. Ordinary and optimized paths must both pass fidelity;
the optimized path must show completed bulk-copy calls and no fallback.

The first live comparison completed with **fidelity PASS but bulk-path FAIL**.
Both paths preserved all 20,000 technical rows, keys, nullable integers,
decimals, dates and Unicode/empty/NULL text. The optimized path recorded
two fallbacks and zero bulk-copy entries/completions. Its faster elapsed
time is explicitly not evidence of bulk loading. Evidence is retained in
`.local\fabric-sql-loading-proof.json`; all three disposable items were
deleted and their absence verified.

Inspection of the pinned JDBC 12.10 source identified an unconditional
`DATE` rejection in the batch-bulk path's `checkValidColumns` method.
The supported JDBC 13.2.0 implementation limits this rejection to Azure DW.
The next comparison pins `mssql-jdbc-13.2.0.jre11.jar` with Maven SHA-256
`ba70825e289963260772daa4d4f0ad5c8e10ef62cea7e6b5bfd3c56402486a1e`.
OHDSI package versions and loader code remain unchanged. This is a
loading-specific driver change, not a claim that the earlier 12.10
authentication/DDL proof was invalid.

The JDBC 13.2 comparison **passed**. All 20,000 technical rows reconciled
on both paths, including keys, nullable integers, decimals, leap-year dates,
Unicode, empty strings, embedded tabs/newlines and NULLs. The optimized path
recorded **two bulk-copy entries, two completions and zero fallbacks**.
Ordinary insertion took 1.118 seconds and bulk insertion 0.636 seconds
(about 1.76x for this small fixture). These timings are not a full-export
throughput forecast. R GC peak measurements were approximately 117 MB;
these are not total process/JVM memory measurements.
Evidence is `.local\fabric-sql-loading-jdbc132-proof.json`.
All three disposable items were deleted and their absence verified.

The synthetic source-load proof **passed** using unchanged upstream
`CreateSyntheaTables` and `LoadSyntheaTables`, JDBC 13.2 and **explicit ordinary
parameterized batches**. All **744,064 rows across 18 tables** matched the
fingerprint-verified source manifest, including 100 patients, 23,183 encounters
and 275,918 observations. Source insertion took **54.456 seconds**, excluding
upload, package installation and session startup. Instrumentation confirmed
zero bulk-copy calls and zero fallbacks, as intended for this source path.
Evidence is `.local\fabric-synthetic-source-ordinary-proof.json`.
All three disposable items were deleted and their absence verified.

The earlier source-bulk attempts failed while loading `claims_transactions`
with server error 40197/4815, followed by a closed-connection error. Original
and instrumented evidence remains in
`.local\fabric-synthetic-source-loading-proof.json` and
`.local\fabric-synthetic-source-diagnostics.json`. This is a separate
compatibility boundary from the successful typed technical bulk fixture.
The runtime inferred `FROMDATE` and `TODATE` as POSIXct; the upstream source
loader does not include these columns in its explicit Date conversion list.
That is relevant to further bulk/type investigation, but an isolated
minimal reproduction has not established the exact 4815 cause.
Do not enable source bulk loading merely because the technical fixture passed.
No source records, source files or upstream functions were changed or dropped.

Source row-count reconciliation does not establish field-by-field clinical
fidelity. In particular, the upstream loader's timestamp-to-date behavior and
the source DDL's unqualified NUMERIC columns remain baseline limitations;
financial precision and sub-day analyses are not established by this proof.
Vocabulary loading and OMOP clinical transformations were not performed.

Full vocabulary memory/throughput, clinical conversion and Delta publication
remain unproven.
The runner removes only its own
uniquely named items after confirming the notebook has terminated.
For a repeat run, select a new evidence file:

```powershell
python .\tools\probe_fabric_sql_loading.py `
  --tenant <approved-temporary-tenant-id> `
  --workspace <approved-temporary-workspace-id> `
  --report .\.local\fabric-sql-loading-repeat.json
```

Add `--sample .\.local\synthea-proof-100` to also run the synthetic source-load
proof. File hashes are checked before cloud creation and again during upload.
Only the isolated `converter-csv` directory is uploaded, not FHIR, logs or
unsupported exports. Uploaded source files are deleted with the disposable
lakehouse after the proof; they are not a published workshop data release.

Synthea-generated patient records are synthetic data, not real business
records. The restriction on real business-row values does not classify
Synthea outputs as business data. Vocabulary licensing and D13's
no-redistribution boundary remain separate.

The pinned DatabaseConnector 7.1.0 `insertTable` implementation uses 10,000-row
parameterized batches for SQL Server. Its `bulkLoad = TRUE` dispatch does
**not** select a native SQL Server bulk loader; that flag alone does not solve
the large-vocabulary load.

An existing Microsoft-driver option was the first experiment rather than adding
a custom loader or pruning vocabularies: `useBulkCopyForBatchInsert=true`.
The pinned OHDSI Java helper calls `PreparedStatement.executeBatch()` with
single-row parameterized INSERT SQL, matching the documented eligibility for
that option. The original 12.10 experiment fell back on DATE; the
13.2 proof above establishes successful bulk-path use. This preserves
upstream R loading and transformation code. It does not resolve the R loader's
whole-table memory use or guarantee throughput on the F8 target.

Before uploading/loading the full vocabulary, the disposable technical
Fabric proof compared the default and optimized paths, including integer,
decimal, date, Unicode, empty-string and NULL round trips, row/key counts,
and runtime/memory measurements. Verify actual bulk-path use: Microsoft's
documentation warns that the driver may log a bulk-copy error and fall back
to regular batch inserts. A connection flag or a fast timing alone is not
proof that bulk copy ran. Retain the existing encrypted native JDBC and
runtime-token callback path; do not add credentials or change tenant settings.
The optimized technical path has passed. Full vocabulary loading and
clinical conversion have not yet occurred; synthetic source loading is
being checked separately above.

References inspected for this loading decision:

- [Pinned connector insert dispatch and batch size](https://github.com/OHDSI/DatabaseConnector/blob/68ef37d156daa729b9539d500aa4475a831e1a22/R/InsertTable.R)
- [Pinned Java helper executeBatch path](https://github.com/OHDSI/DatabaseConnector/blob/68ef37d156daa729b9539d500aa4475a831e1a22/java/org/ohdsi/databaseConnector/BatchedInsert.java)
- [Microsoft JDBC bulk-copy batch option and fallback limitations](https://learn.microsoft.com/en-us/sql/connect/jdbc/use-bulk-copy-api-batch-insert-operation?view=sql-server-ver17)

#### Full vocabulary and OMOP build - synonym width failure under investigation

The reusable runner now accepts `--vocabulary`, `--convert`, and
`--retain-on-success`. The full merged nine-table vocabulary and the validated
100-patient sample were fingerprint-checked and uploaded to the temporary
target. Package and synthetic source phases passed, but the full vocabulary
load failed on `concept_synonym_name`: JDBC reported source `VARCHAR(1001)`
against target `varchar(1000)`. Instrumentation recorded 11,741 completed
bulk-copy calls, one incomplete call, and zero fallbacks. Do not interpret
these calls as a reconciled full vocabulary load. All three owned resources
were deleted and their absence verified. Full vocabulary reconciliation and
clinical conversion remain unproven. Aggregate execution evidence is in
`.local\fabric-full-vocabulary-omop-proof.json`.

Local Python CSV profiling found 2,805,327 synonym rows, with maximum Unicode
character count, UTF-8 byte count, and UTF-16 code-unit count all 1,000. No row
exceeded those limits under that parser. The smaller `--synonym-width-only`
diagnostic has now isolated the discrepancy to `data.table::fread`: it produces
one 1,001-character/byte value before `readr::type_convert`, which leaves that
width unchanged. This is an input serialization/parser compatibility issue, not
evidence that the vocabulary requires a wider OMOP column. The diagnostic's
three resources were deleted and their absence verified. Aggregate evidence is
in `.local\fabric-synonym-width-proof.json`; private exception details remain
local and excluded from Git.

Requoting all synonym fields with `csv.QUOTE_ALL` did not resolve the extra
character. The full-table R/Python canonical-checksum comparison correctly
rejected that attempt before the boundary insert. Its notebook also reported
`Failed`, demonstrating that the terminal Python assertions propagate SparkR
semantic failure to the job status. All three probe resources were deleted and
their absence verified; evidence is `.local\fabric-synonym-quoted-proof.json`.

The initial synonym-only preparation created a separate full input directory,
writing synonyms as unquoted TSV. It rejected leading quotes, boundary whitespace,
tabs, and line breaks rather than changing those values. It verified all source
fingerprints, compared every original/prepared parsed record, copied the other
eight tables unchanged, and recorded the new file fingerprint and an expected
canonical parsed-data checksum. The original merge remained untouched;
no rows or values are removed or truncated and no CDM types are widened.
Local preparation preserved all 2,805,327 synonym records. The prepared manifest
retains the existing clinical-review requirement.

The prepared-input diagnostic passed in Fabric:
`.local\fabric-synonym-unquoted-proof.json`. All 2,805,327 R-parsed records match
Python's complete canonical checksum, before publication or insertion; maximum
character and UTF-8 byte widths are both 1,000, with zero over-limit values.
The ten longest synonyms round-tripped unchanged through a real JDBC bulk insert
into `varchar(1000)`, with one bulk entry/completion and zero fallbacks.
Technical fixtures isolated the behavior: this runtime's `fread` retains an
extra escape character in both doubled-quote and backslash-quote representations;
an unquoted embedded quote preserves the intended value. The fix changes
serialization, not vocabulary values, CDM widths, or upstream transformations.
All three diagnostic resources were deleted and their absence verified.

The complete retry subsequently failed on the same escaping behavior in another
table: JDBC reported `VARCHAR(257)` against `varchar(255)` for `concept_name`.
The synonym checksum gate still passed, and all 744,064 synthetic source rows
matched across the 18 tables. This proves that synonym-only serialization was
not a complete vocabulary-wide fix. All three retry resources were deleted and
their absence verified. Evidence is
`.local\fabric-full-vocabulary-omop-proof-v2.json`; do not treat the 11,944
completed bulk calls as reconciled vocabulary counts. Combined R/JVM RSS peaked
at approximately 8,290 MiB; the reported failure was a string-width exception,
not an observed out-of-memory exception.

Preparation has therefore been generalized without rewriting any input.
`tools\prepare_vocabulary_for_r.py --source <merged-folder> --output <profile.json>`
now creates a fingerprint-bound reader profile. Text tables use a proper
`readr::read_tsv` CSV reader; the three large structural/numeric tables may retain
`fread` only after a byte-level eligibility scan. Every CSV-reader table gets a
complete canonical-value checksum and boundary record indices covering maximum
character, UTF-8 byte, UTF-16 unit and quote-bearing widths. Leading quotes,
embedded delimiters/newlines, and boundary whitespace are no longer rejected
or rewritten. Live R validation of this generalized adapter is still pending.

The full profile was generated successfully from the original, unchanged merge:
`.local\vocabulary-parser-profile.json`. Six tables require the CSV reader;
the three large structural/numeric tables passed fast-reader eligibility.
The source `concept_name` maximum is 255 characters, bytes and UTF-16 units,
confirming that the reported 257 is not a genuine source-width requirement.

The runner accepts `--vocabulary-parser-profile` for full builds and
`--vocabulary-parser-only` for a smaller diagnostic. That diagnostic uploads only
the CSV-reader tables, compares their entire parsed contents with Python, checks
that character values survive type conversion, and round-trips boundary records
through the real OMOP SQL column types with actual JDBC bulk execution.
It is not a full vocabulary load or clinical conversion.

Live verification is currently blocked by capacity, before resource creation.
Both `.local\fabric-vocabulary-parser-proof.json` and its `-v2` retry received
HTTP 429 `CapacityLimitExceeded` while creating the temporary SQL database.
The service reports: "Your organization's Fabric compute capacity has exceeded
its limits. Try again later." It supplied no `Retry-After` value. The approved
F8 capacity is still `Active`, and the workspace is still assigned to that
capacity. Both attempts verified zero remaining owned resources.
No capacity size, workspace assignment or billing settings have been changed.
The generalized adapter therefore remains unproven against live R/SQL until
capacity recovers or an explicitly approved capacity change is made.

`tools\fabric_omop_conversion.R` exposes a notebook-callable function with a
runtime connection factory rather than tenant credentials or target IDs.
The vocabulary I/O wrapper now replaces the upstream `fread`-only loop while
retaining its date conversions, numeric type conversion and seven drug-strength
NULL-to-zero rules. Character whitespace is explicitly preserved and checked.
No CDM widths are changed, and the upstream map/rollup and clinical event
transformations remain unchanged. The wrapper loads text tables first, uses
bounded million-row insertion slices, records per-table stages, and immediately
reconciles each count before proceeding to the largest structural tables.
It requires completed bulk-copy calls without fallback and a final nine-table
reconciliation before conversion. The SparkR JVM heap is bounded at 4 GiB.
Measurements include the combined R/JVM process RSS high-water mark, R GC peak,
JVM heap limit, and stage timings; they exclude separate Spark processes.
Clinical gates cover person counts/keys, core person references, visit date
ordering, and source-to-OMOP diabetes/HbA1c counts, concepts and units. Broader
mapping exceptions and financial/sub-day fidelity remain separate review work.

Successful build resources are retained deliberately for publication; failed
runs retain the existing owned-resource cleanup behavior. This is a validation
build, not a workshop release. The runner's `--publish-from <successful-report>`
mode resolves the retained resources and invokes `tools\fabric_omop_publish.py`.
The publisher uses an input-fingerprinted Delta schema, checks every published
table's count and types, and activates its data-foundation manifest only after
all gates pass. Reruns reuse only manifest-verified tables; unexplained existing
tables fail explicitly instead of being overwritten. The publisher is
implemented locally but has not yet been executed against the full build.
These reusable functions must still be wired into D14's Git-managed notebook
and bootstrap pipeline artifacts.

The failed run also exposed that Fabric can mark a notebook job `Completed`
after a SparkR stage throws an error. The runner correctly rejected its failed
semantic assertions. Newly generated loading notebooks now include a final
Python assertion cell so the notebook/pipeline itself fails when any persisted
stage assertion fails; service job status alone is not the acceptance gate.

### Live proof and portability acceptance

1. **Completed for the temporary target:** target-tenant sign-in, workspace/
   capacity inspection and tenant-switch inspection. Confirm effective feature
   applicability and authoring entitlement separately; do not infer participant
   permissions or license coverage from an administrator login.
2. **Completed for the temporary target:** create and run disposable
   schema-enabled lakehouse/notebook items using a generated technical dataset;
   verify Spark/Delta and notebook-definition deployment mechanics, then remove
   the items. Empty data-agent creation also passed. This is not an
   OMOP-conversion or grounded-agent proof.
3. **Source preparation, vocabulary merge and core mapping gate completed:**
   prove a practical SQL Server loading path and its type/null fidelity. Keep
   the broader source-mapping and unit exceptions explicit. Reuse the generated
   fixed-seed population, combined local vocabulary tables and proven runtime,
   execute a real OMOP 5.4 conversion and
   publish the core clinical/vocabulary tables. Check referential integrity,
   domains, mappings, dates and known diabetes/HbA1c queries.
4. Under a participant-equivalent identity, complete notebook -> semantic
   model -> data agent -> report with matching aggregate results. Check shared
   reads, blocked shared writes and successful participant-local writes.
5. Exercise the chosen GitHub bridge without forwarding clinical row values
   into GitHub Copilot. Use schemas, code and redacted aggregate checks.
6. Recreate the release in a clean second target with fresh bindings; repeat
   the same checks. Then load-test realistic concurrent sessions separately.
7. Repeat tenant/license/feature and participant-path checks in HDAA before the
   event. New/scaled capacity can take up to 24 hours to be recognized by
   Power BI Copilot; tenant-setting propagation can take up to an hour.
   A last-minute redeployment must not become first-time environment validation.

### Primary references

All sources below were checked on October 19, 2026. Documentation establishes
supported paths and constraints; it does not replace a live target-tenant test.

- [OHDSI converter README at inspected commit](https://github.com/OHDSI/ETL-Synthea/blob/9ee6eb1b933c70af7b80711332aa92327af1f7c5/README.md)
- [Converter source-version guard](https://github.com/OHDSI/ETL-Synthea/blob/9ee6eb1b933c70af7b80711332aa92327af1f7c5/R/CreateSyntheaTables.r)
- [Converter map/rollup version guard](https://github.com/OHDSI/ETL-Synthea/blob/9ee6eb1b933c70af7b80711332aa92327af1f7c5/R/CreateMapAndRollupTables.r)
- [Converter event-loading version guard](https://github.com/OHDSI/ETL-Synthea/blob/9ee6eb1b933c70af7b80711332aa92327af1f7c5/R/LoadEventTables.r)
- [Fabric Copilot enablement](https://learn.microsoft.com/en-us/fabric/fundamentals/copilot-enable-fabric)
- [Fabric licensing and authoring rights](https://learn.microsoft.com/en-us/fabric/enterprise/licenses)
- [Power BI service model editing](https://learn.microsoft.com/en-us/power-bi/transform-model/service-edit-data-models)
- [Copilot in web modeling](https://learn.microsoft.com/en-us/power-bi/transform-model/copilot-web-modeling)
- [Fabric data agents](https://learn.microsoft.com/en-us/fabric/data-science/concept-data-agent)
- [Data agent tenant settings](https://learn.microsoft.com/en-us/fabric/data-science/data-agent-tenant-settings)
- [Copilot report creation and limitations](https://learn.microsoft.com/en-us/power-bi/create-reports/copilot-create-reports)
- [Power BI Copilot requirements and propagation](https://learn.microsoft.com/en-us/power-bi/create-reports/copilot-introduction)
- [Direct Lake variants and source constraints](https://learn.microsoft.com/en-us/fabric/fundamentals/direct-lake-overview)
- [OneLake shortcuts](https://learn.microsoft.com/en-us/fabric/onelake/onelake-shortcuts)
- [Reusable Codespaces scaffold](https://github.com/softcraftsman/fabric_workshop_codespace/tree/53ca235aad034a55ecda7def6a02c2fe90f30c1e)
- [GitHub Copilot seat assignment](https://docs.github.com/en/copilot/concepts/billing-and-usage/organizations-and-enterprises/seats-and-billing-cycles)
- [Codespaces organization access](https://docs.github.com/en/codespaces/managing-codespaces-for-your-organization/enabling-or-disabling-github-codespaces-for-your-organization)
- [Power BI Authoring MCP prerequisites and limits](https://learn.microsoft.com/en-us/power-bi/developer/mcp/power-bi-authoring-mcp)
- [Ontology current/old experience and graph behavior](https://learn.microsoft.com/en-us/fabric/iq/ontology/overview)
- [Schema-enabled lakehouse creation API](https://learn.microsoft.com/en-us/rest/api/fabric/lakehouse/items/create-lakehouse)
- [Notebook creation API](https://learn.microsoft.com/en-us/rest/api/fabric/notebook/items/create-notebook)
- [Item execution API](https://learn.microsoft.com/en-us/rest/api/fabric/core/job-scheduler/run-on-demand-item-job)
- [Data-agent definition export API](https://learn.microsoft.com/en-us/rest/api/fabric/dataagent/items/get-data-agent-definition)
- [Data-agent creation API](https://learn.microsoft.com/en-us/rest/api/fabric/dataagent/items/create-data-agent)
- [Fabric R notebook support](https://learn.microsoft.com/en-us/fabric/data-science/r-overview)
- [Fabric R library management](https://learn.microsoft.com/en-us/fabric/data-science/r-library-management)
- [Fabric SQL database overview](https://learn.microsoft.com/en-us/fabric/database/sql/overview)
- [Fabric SQL database connectivity](https://learn.microsoft.com/en-us/fabric/database/sql/connect)
- [Fabric SQL database limitations](https://learn.microsoft.com/en-us/fabric/database/sql/limitations)
- [Inspected vocabulary loader](https://github.com/OHDSI/ETL-Synthea/blob/9ee6eb1b933c70af7b80711332aa92327af1f7c5/R/LoadVocabFromCsv.r)
