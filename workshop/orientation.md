# Orientation: clinical vocabulary to Fabric capabilities

## Before opening a lab

Use the workshop Fabric account and the organizer's approved guidance link.
Confirm the displayed account/tenant in the browser. Open your individual
workspace and its schema-enabled lakehouse; do not use the shared foundation as
your writable workspace. No local installs or GitHub account are required yet.
Do not upload real patient information. Do not export licensed vocabulary files.

## Terminology crosswalk

| Clinical/data concept | Workshop meaning | Fabric capability |
|---|---|---|
| Patient | Synthetic OMOP `person`; not care-site affiliation | OneLake Delta tables / patient dimension |
| Encounter | OMOP `visit_occurrence`, not a merged admission | Notebook / fact table |
| Standardized clinical code | OMOP concept with vocabulary/domain/validity, not just text | Spark joins and curated tables |
| Clinical cohort | Explicit age, concept hierarchy, time and observation criteria | Notebook SQL/PySpark |
| Clinical KPI | Provisional numerator, denominator and date role | Explicit semantic-model measure |
| Data quality | Keys, mapping, units, dates, missingness and coverage | Build gates and independent queries |
| Conversational analytics | Grounded aggregate answers, not medical advice | Data agent with approved sources |
| Presentation | Three KPI cards with consistent filters | Browser Power BI report |
| Operational orchestration | Prerequisites, execution order, evidence and recovery | Bootstrap pipeline (integration gate pending) |
| Event/real-time workloads | Useful wider Fabric capabilities, not required here | Eventstreams/Eventhouse/Activator (overview only) |
| Graph/image analysis | Optional clinical extensions | Native ontology/DICOM deferred |

## Selected architecture

Synthetic Synthea 3.3.0 -> upstream OHDSI OMOP 5.4 conversion ->
fingerprinted validated Delta publication -> provisional Gold release ->
read-only shared tables -> participant lakehouse shortcuts ->
individual notebook/model/agent/report. Hack teams later use one designated
participant workspace; access to other individual workspaces stays private.

**Why curate first?** A conversational answer cannot repair a wrong denominator.
Gold preserves reproducible input versions and clinical choices; the semantic
model centralizes measures; the agent and report consume those definitions.
Alternative: analyze raw OMOP directly for exploration, but do not silently
substitute a raw query for a defined KPI.

## Honest environment tour

The repository contains local starter/solution notebook definitions, executable
Gold code, a semantic-model contract, agent instructions and a report layout.
It does not establish a live OMOP release, working browser Copilot, grounded
agent answers, licensing, shared-read permissions, capacity for 50-100 learners,
or clean-tenant deployment. Current compute-capacity 429 failures remain a
platform readiness blocker despite an Active capacity state.

During the live orientation, the facilitator labels each item **available and
checked**, **available but unverified**, or **not yet available**. If the data
foundation is unavailable, use the schema and fictional boundary exercises for
discussion only; do not claim a completed data lab or invent patient counts.

## Roles and day flow

Fabric Copilot helps with notebook/model/report tasks where enabled.
GitHub Copilot helps edit and test workshop source code in the later bridge.
Neither substitutes for clinical review or grants data permissions.

Four guided labs each use a 5-minute demo and 25-minute practice block. Then
take the proposed 15-minute bridge into the open hack. All event activities
must finish by **4:00 PM Central on November 9**. See the facilitator guide for
the proposed within-day schedule and rehearsal gates.
