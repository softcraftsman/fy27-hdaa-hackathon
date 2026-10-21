# Open hack — six core-safe topic briefs

Use one designated participant workspace per team of 4-6. Confirm owner and
teammate access without changing other individual workspaces. No one writes
to the shared foundation. Each project uses at least two lab artifacts and
finishes with a small reproducible demo, not a new clinical product.

These six bounded core topics are a safe starting set. They do not establish
coverage of optional clinical scenarios in the original outline.
`starter-queries.sql` contains executable browser SQL starting points H1-H6;
bind only the approved Gold schema. The native Hack Starter notebook is a
second entry path and does not depend on a completed guided lab.

| Topic | Available contract tables / supported question | Bounded example project and minimal demo | Reuse at least two artifacts |
|---|---|---|---|
| 1. Diabetes control by age | dim_patient, fact_diabetes; how does provisional control differ by age band? | H1 -> age-band table and bar chart; show eligible denominator and snapshot date, no causal claims | Lab 1 cohort logic + Lab 2 measure + optional Lab 4 chart |
| 2. Missing-result transparency | fact_diabetes; how many eligible people have no valid in-window result? | H2 -> missing vs present aggregate; compare inclusive control vs measured-only as explicitly different definitions | Lab 2 QA measures + Lab 3 guarded explanation |
| 3. Readmission denominator audit | fact_inpatient_episode; how do eligibility and censoring affect interpretation? | H3 -> eligible/ineligible/readmitted counts; explain same-day transfer and day-30 boundary with bridge-style fixtures | Lab 1 notebook + Lab 2 rate + optional Lab 4 card |
| 4. LOS and transfer rollup | fact_inpatient_episode; what is the distribution of completed-episode LOS? | H4 -> LOS buckets; show merged episode vs source-visit counts and why weighting changes a mean | Lab 1 notebook + Lab 4 visual |
| 5. Utilization over a fixed year | dim_date, fact_encounter; how do raw visit counts change by month? | H5 -> 12/13 partial-calendar-month buckets over the exact 365 days; include zero months and distinguish visits from people | Lab 2 Encounter Count + Lab 3 question + Lab 4 chart |
| 6. Cohort quality and explainability | dim_patient, fact_diabetes; do key, result-window and denominator invariants hold? | H6 -> invariant audit with zero expected violations; create an agent glossary/refusal test and show a passed assertion | Lab 1 checks + Lab 3 instructions, Copilot bridge tests |

## Working agreement

1. Write your question, date role, population and acceptance check.
2. Run one starter query and save the query/notebook in the team workspace.
3. Ask Copilot for one bounded code/measure improvement using schemas and
   fictional fixtures only; review and test it.
4. Connect a second lab artifact. Reconcile its aggregates against the query.
5. Save a two-minute demo: question, definition, result, validation and limitation.
   Export only approved code/aggregate screenshots through the organizer path.

## Evidence-gated extensions (not promised)

- ED metrics require reviewed Visit concept coverage and enough rows; do not
  relabel all encounters as emergency visits.
- Sepsis needs validated onset/timing evidence; the upstream date-truncation
  path does not establish that. Use utilization instead.
- Drug-interaction analysis needs an approved interaction knowledge source and
  validated exposure timing; temporal coexistence does not prove treatment or
  interaction. No such source is included.
- DICOM and native ontology remain deferred. No image findings, simulated
  study linkage or graph functionality is claimed.
- Authentic CMS ratings require authoritative sources and formal specifications;
  these educational KPIs are not ratings.

If the frozen release has no eligible inpatient episodes, topics 3/4 become
boundary-fixture demonstrations, not a fabricated live rate. Choose another
live-data topic for the final demo and state the coverage limitation.
