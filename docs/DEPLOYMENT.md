# Deploy the HDAA workshop

## Prerequisites

The environment owner prepares these before Git sync:

- An enabled paid Fabric capacity and a supported region. Budget and measure
  the workload; an `Active` capacity can still reject requests for overage.
- A Fabric-enabled tenant and an operator with permission to create and run
  notebooks, lakehouses, SQL databases and pipelines in the target workspace.
- Permission for runtime token acquisition, OneLake access and required public
  pinned package downloads. SQL database authentication uses runtime Entra
  tokens; no SQL passwords are stored.
- A private Git repository and authorized Fabric Git connection. Upload this
  local project to the chosen private repository, then select its `fabric`
  directory for workspace synchronization.
- A restricted, authorized OneLake source folder (for example `Files/vocabulary`),
  containing all nine uppercase OMOP vocabulary TSV files plus a successful
  `merge-manifest.json`. The manifest records complete row counts, byte sizes
  and SHA-256 fingerprints. Keep this bundle immutable once deployed.
- Appropriate Power BI, Copilot and data-agent licensing and tenant switches
  for the participant experiences. These are not provisioned by Git sync.

The vocabulary folder is an external, licensed input. Its acquisition and
authorization are prerequisites, not a hidden dependency on a developer's
`.local` directory.

## Git sync and the entry pipeline

1. Synchronize the Git-managed items under `fabric` into the target workspace.
2. Verify the **HDAA Workshop Bootstrap** pipeline references **HDAA Bootstrap**
   in the same workspace. The repository stores a logical notebook ID and
   same-workspace placeholder, not an old tenant's physical GUID. Rebinding
   must pass the clean-deployment acceptance gate before event release.
3. Run the pipeline with its `config_json` parameter:

```json
{
  "release": "hdaa_v1",
  "population": 2500,
  "as_of": "2026-10-01",
  "seed": 20261109,
  "vocabulary_uri": "abfss://<source-workspace-guid>@onelake.dfs.fabric.microsoft.com/<source-lakehouse-guid>/Files/vocabulary"
}
```

Replace only the parameter values, not notebook source. The source can live in
another authorized workspace. The pipeline's execution identity needs read
access. Do not include access tokens, SAS query strings or passwords.

## What the bootstrap does

The bootstrap reads the vocabulary manifest, fingerprints configuration and
packaged code, and creates release-isolated resources. It provisions a
schema-enabled lakehouse and staging SQL database, generates a self-contained
worker notebook with target-specific bindings. A second pipeline activity runs
that worker after preparation; the preparation notebook does not keep an idle
Spark session alive throughout conversion.

The worker generates synthetic source records in Fabric, validates the pinned
source schema and dependency hashes, stages authorized vocabulary, and profiles
CSV readers against complete parsed-value checksums. It installs pinned OHDSI
packages in session scope, loads source records with ordinary JDBC batches, and
loads vocabulary through the verified bulk path. Every vocabulary table must
reconcile before clinical conversion begins.

After clinical core checks, the worker publishes input-fingerprinted OMOP
Delta tables, reconciles publication and creates Gold outputs. It then creates
a reference Direct Lake model from the persisted Gold schema, compares five
DAX KPI measures against independent Spark aggregates, and provisions a bound
PBIR report and data-agent draft through the supported item-definition APIs.
It invokes the data-agent staging publish API and verifies the published
configuration rather than treating draft file presence as publication.
Reference definitions are read back before acceptance.
The four versioned starter/solution/Gold/hack notebooks are also created from
the bundled workshop sources and listed in `references.json`; they need no
separate Git synchronization or manual import. Participant-writable notebooks
must use participant-owned target lakehouses, not organizer-owned outputs.
Core checks do not replace broader clinical mapping review or approval of KPI
definitions.

The model retains the Gold table/column names so the lab DAX and reference
queries address the same entities. Measures have descriptive names, formats
and folders. Raw HbA1c doubles retain their source type rather than silently
rounding physiological observations to a different numeric representation.

The four labs use these reference outputs as recovery artifacts. Tenant-specific
model credentials, report rendering, agent conversations and participant access
must pass their own acceptance gates; creating item definitions does not prove
those browser experiences work. Inspect `Files/r-compat/references.json` for
resolved item IDs, the five KPI comparisons and explicitly unverified gates.

The runtime uses Microsoft's published
[semantic-model](https://learn.microsoft.com/en-us/rest/api/fabric/articles/item-management/definitions/semantic-model-definition),
[PBIR report](https://learn.microsoft.com/en-us/rest/api/fabric/articles/item-management/definitions/report-definition)
and [data-agent](https://learn.microsoft.com/en-us/rest/api/fabric/articles/item-management/definitions/data-agent-definition)
definition contracts. Tenant feature enablement and identity permissions are
external prerequisites, not settings the pipeline silently changes.

## Safe reruns and recovery

- Pipeline concurrency is one. Do not start the worker manually or run another
  pipeline against the same release while a build is active.
- A successful build revalidates manifest-backed Delta outputs on rerun.
- After a reconciled foundation reaches `FOUNDATION_READY`, reference-stage
  failures can be resumed by rerunning the same pipeline. Verified data is
  reused, item definitions are checked without replacement, and an active
  semantic-model refresh is reattached rather than duplicated.
- A failed or incomplete worker is retained for diagnosis and refuses an
  automatic destructive reset before the foundation gate. Resolve the cause
  and use a new `release` parameter to build in isolation.
- Changed code, configuration or vocabulary manifest produces a separate build
  identity. No existing shared dataset is silently overwritten.
- Do not run manual reset SQL against a shared foundation. See the
  [operations guide](OPERATIONS.md) for explicit cleanup boundaries.

## Portability acceptance

Run from a clean target after Git sync, then run again without source edits.
Confirm resource binding, source provenance, Delta/Gold counts and safe reuse.
A manually uploaded test notebook is useful technical evidence but does not
prove this Git entry path.
