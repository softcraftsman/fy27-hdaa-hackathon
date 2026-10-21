# HDAA Fabric healthcare workshop

Build a reproducible, fully synthetic Synthea 3.3.0 → OMOP 5.4 foundation and
teach the Notebook → Semantic Model → Data Agent → Report workflow, followed
by a GitHub Copilot bridge and open hack.

## Start here

| Role | Entry point |
| --- | --- |
| Environment owner | [Deployment guide](docs/DEPLOYMENT.md) |
| Workshop maintainer | [Operations and recovery](docs/OPERATIONS.md) |
| Delivery lead | [Release acceptance](docs/ACCEPTANCE.md) |
| Participant or coach | [Workshop materials](workshop/README.md) |
| Project lead | [Decision register and task plan](WORKSHOP-TASK-PLAN.md) |

## Deployment contract

After documented tenant prerequisites, sync the `fabric` directory into a
Fabric workspace and run **HDAA Workshop Bootstrap** once. Supply environment
configuration as a pipeline parameter; do not edit notebook source or run
notebooks manually. The bootstrap discovers the target workspace, provisions
schema-enabled release resources, binds a worker at runtime, and checks
persisted validation gates before reporting success. The worker also provisions
a Gold-bound reference semantic model, report and data agent; browser and
participant acceptance remain separate release gates.

The Git-managed bootstrap packages its runtime code. The `tools` directory is
the editable source and local validation tooling, not a requirement on the
deployment operator's computer.

**Release status:** development. Local checks are not evidence of a completed
Fabric run, a working clean-tenant deployment, or participant readiness. Use
the acceptance checklist rather than the presence of files as the release gate.

## Data and licensing

Synthea records are synthetic, not real patient records. Licensed terminology is
separate: acquire and authorize the required vocabulary for hosted training,
stage it in restricted OneLake storage, and keep archives and table extracts
out of Git and participant packages. Never substitute clinical production data.

Shared foundations are organizer-owned. Participants write only to their own
workspaces or explicitly assigned team outputs. DICOM and native ontology are
not included in the core release.

## Maintaining the source bundle

Run local tests from the repository root:

```powershell
python -m unittest discover -s .\tools -p "test_*.py"
python .\tools\build_fabric_project.py
python .\tools\build_fabric_project.py --check
```

Commit the regenerated Fabric artifacts with their source changes. Keep tenant
credentials, local runtime evidence, downloaded dependencies, synthetic row
exports, and licensed vocabulary outside the tracked project.
