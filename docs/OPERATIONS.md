# Workshop operations and recovery

## Capacity

An enabled F8 can be `Active` while Fabric rejects new work with HTTP 429
`CapacityLimitExceeded`. Do not assume this means the capacity is paused, and
do not suspend/resume an active capacity to bypass throttling.

For the approved development capacity, the local overnight driver can resume a
paused capacity and wait for compute recovery. It cannot change SKU, billing,
workspace assignment or participant permissions. It checks tenant identity,
resolves the exact capacity ARM resource and resumes only that resource.

Capacity scaling requires separate explicit cost authorization. No scaling is
part of the current operating policy.

## Bounded overnight validation

`tools\run_workshop_build.py` is a local development proof driver, not the
production deployment mechanism. It runs the small CSV/typed-SQL boundary
proof, a 100-patient full build, Delta publication and a publication rerun.
With `--rehearse-bootstrap`, it then runs the packaged 2,500-patient bootstrap
pipeline and a safe rerun in the approved workspace. This REST-installed rehearsal
does not substitute for testing Git sync and rebinding in a clean tenant.
Arguments explicitly identify the approved tenant, workspace and capacity.

The driver retries only pre-job capacity rejections with verified cleanup.
It does not retry semantic failures, blindly replay ambiguous mutations, or
start another full load after clinical validation fails. Retry time is bounded
by `--retry-hours` (six hours by default, maximum twelve).
The journal records an absolute UTC retry deadline as well as checking elapsed
time. If the development computer sleeps past that deadline, waking does not
start another capacity check or extend the retry budget. Azure CLI token
timeouts stop the controller with a persisted `BLOCKED` state.

Each invocation writes a new local evidence directory:

| File | Purpose |
| --- | --- |
| `state.json` | Aggregate stage state, capacity actions and bounded retry events |
| `<stage>-<attempt>.json` | Detailed technical proof and cleanup evidence |
| `<stage>-<attempt>.log` | Local command diagnostics |
| `*.private.json` | Restricted exception details; never publish in Git |

Successful staging resources are retained for publication. Failed disposable
proofs delete only their explicitly owned items and verify their absence.
Missing cleanup evidence is a stop condition, not permission for broad deletion.

## Pipeline-visible failures

SparkR may emit an error without failing the enclosing notebook job. Python
checks the persisted package/source/OMOP results before publication so this
cannot masquerade as a successful foundation.

Interpret the gates independently:

| Evidence | What it proves |
| --- | --- |
| Typed JDBC fixture | Technical types/nulls and actual bulk execution |
| Source counts | Loading completeness for 18 synthetic source tables |
| CSV canonical checks | Reader fidelity for complete text-table records |
| Vocabulary counts | Nine-table full vocabulary loading completeness |
| Clinical core checks | Bounded person/visit/reference/diabetes/HbA1c checks |
| Delta manifest | Publication count/type reconciliation and rerun reuse |
| Gold manifest | Curated contract reconciliation; business approval remains separate |
| `references.json` | Read-back reference item IDs and five DAX/Spark aggregate comparisons; not browser or conversational readiness |
| Participant rehearsal | Actual browser capabilities, access and recovery |

Bulk call counters are not row counts. A CSV diagnostic is not a vocabulary
load. A notebook marked `Completed` is insufficient without persisted gates.

## Recovery and cleanup

For a failed production worker, retain the aggregate stage and private logs,
correct the root cause, and choose a new release identity. Do not truncate
vocabulary terms, widen CDM columns or prune records to bypass a parser failure.

If `worker-state.json` has reached `FOUNDATION_READY`, only the reference
experience remains incomplete. Check the `stage` and `error_class` in
`Files/r-compat/references.json`. Model credential or permission failures stop
immediately; configure the authorized connection in Power BI Service rather
than retrying credentials, changing role membership or rebuilding the data.
Rerun the same pipeline after resolving that prerequisite. A successful
reference build still records report rendering, agent answers and participant
rehearsal as unverified until those checks are actually executed.

For a participant failure, copy the tested continuation artifact into the
participant's own workspace. Do not reset or grant write access to the shared
foundation.

Delete only resources positively identified as belonging to a retired release,
after confirming that reports, models, agents and other participants do not
depend on it. No automatic broad workspace teardown is supplied.
