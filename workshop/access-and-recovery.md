# Access and independent recovery

## Fabric-first checklist

1. Sign in with your dedicated Fabric account. Verify the event tenant, your
   individual workspace and the organizer guidance page are accessible.
2. Open your participant lakehouse. It must be schema-enabled and contain
   organizer-provided shared OMOP/Gold table shortcuts with read access.
3. Open the starter notebook and confirm its default lakehouse is **your local
   lakehouse**, not the shared one. You need permission to save local outputs.
4. For model/report authoring, confirm your authoring license and workspace
   permissions. Viewing rights alone are not authoring rights.
5. Before the bridge only, confirm GitHub sign-in, assigned Copilot entitlement
   and the approved browser development environment. Never share accounts.

Organizers give each participant an access card listing: participant workspace
and lakehouse links; shared source namespace/fingerprint and as-of; starter and
solution notebook links; reference model/report links; reference agent chat
link; approved material link; coach contact. **Those links are not yet populated
or verified in this offline package.** Do not infer that a named item exists.

## Continue independently after any blocked lab

| Blocked work | Independent entry to next step | Required permission/check |
|---|---|---|
| Lab 1 notebook/cohort | Lab 2 selects five approved shared Gold table shortcuts, not your cohort output | Read shortcuts; local model authoring, or Build on reference model |
| Lab 2 modeling | Lab 3 uses the coach's reference semantic model | Build/read appropriate to agent source; verify with participant identity |
| Lab 3 agent | Lab 4 creates a report directly from the reference model | Build permission and report authoring |
| Lab 4 report | Bridge uses only provided code and inline fictional test cases | Browser Python terminal and GitHub Copilot |
| Bridge environment | Run the same bridge code in a Fabric notebook and review the supplied solution | This is a code-learning fallback, **not** GitHub Copilot acceptance |

Copy/save notebook solutions into your workspace using the supported browser
save-a-copy experience, or import the organizer-provided notebook export if
offered. Never edit the coach's shared original. Reference models remain shared
read-only/Build; create your own reports from them. Reference agents may be used
through approved published chat access, not assumed copy APIs. If copying an
agent is unavailable, create a fresh agent with the supplied instructions or
use the published reference chat.

## Five-minute recovery rule

- 0-2 minutes: check account/tenant, exact lakehouse/schema, source PASS
  fingerprint and the current error. Do not broaden permissions yourself.
- 2-5 minutes: coach switches to a reference artifact; capture the blocked step
  and error class without credentials or row values.
- At five minutes: continue via the next lab's independent entry, not a
  workaround against the shared source.

| Symptom | Recovery |
|---|---|
| Spark startup/capacity 429 | Stop retrying aggressively; coach uses a prepared aggregate demonstration. Record the lab as blocked, not passed. |
| Source table not found | Check approved schema and shortcut visibility. SQL endpoint metadata can lag; coach checks bounded readiness. |
| Existing local cohort/Gold table | Use a new local output name/schema; no overwrite/reset of shared tables. |
| Source manifest absent/failed | Do not build or infer counts. Continue with contract review only. |
| Copilot button absent | Paste reviewed SQL/DAX/manual layout. Coach records feature fallback. |
| No model editing or Build permission | Use coach-provided reference access. Do not change shared model security. |
| Agent unavailable | Use fixed questions and SQL answer references as a query exercise; mark agent execution unverified. |

Keep diagnostic sharing to code, schema and aggregate checks. Even synthetic
row exports and licensed vocabulary are unnecessary in Copilot prompts.
