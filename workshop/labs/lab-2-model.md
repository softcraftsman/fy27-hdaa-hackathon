# Lab 2 — One model, five defensible measures

**5-minute demo + 25-minute hands-on. Browser only.**

## Independent start

Use your participant lakehouse's five approved shared Gold shortcuts and the
access card fingerprint. Do not select Lab 1's local table. If shortcuts or
browser authoring are blocked, use the coach's reference model with Build access
and create your own validation report; mark model creation as blocked.

## Demo: why a relationship is a clinical choice

Compare visit-start date, inpatient discharge date and cohort snapshot date.
Show that the Patient Count dimension is not filtered back from a fact. A
bidirectional fact-to-fact chain can silently change a denominator.

## Practice

1. **0-5:** In the lakehouse browser, create a semantic model from the five tables
   in [the model contract](../model/README.md). Save in your workspace.
2. **5-12:** Open the browser model editor. Create all six relationships exactly
   as specified. Force single-direction one-to-many even for diabetes's
   currently unique person IDs. Remove conflicting autodetected links.
3. **12-18:** Add the five requested measures from `model\measures.dax`, one at a
   time. Add numerator/denominator QA measures if time permits. Apply formats,
   hide raw numeric flags/IDs and add grain/clinical descriptions.
4. **18-22:** Use a report table or browser DAX query view if available to compare
   the five measures to Q01-Q05 with no filters. Then compare an age-band slice
   and the explicit reporting-year filter. Q06 is the age-band reference.
5. **22-25:** Add the AI glossary in metadata; use Prep data for AI UI if enabled.
   Save/reopen and confirm relationships and measures persisted.

Optional Fabric Copilot prompt:
> Propose explicit measures using these exact Gold grains. Retain missing
> eligible HbA1c results in the denominator; calculate readmission over eligible
> merged inpatient episodes. Explain date-role and filter effects before
> suggesting DAX. Do not alter relationships automatically.

## Success checks

- Patient Count / Encounter Count / 30-Day Readmission Rate / HbA1c Control /
  Average LOS match the reference sheet for the same fingerprint and filters.
- Missing eligible labs don't inflate control by disappearing; denominator zero
  yields blank, not 0%. Same-day transfers don't inflate readmissions or LOS.
- Selecting September 1 only removes the October 1 diabetes snapshot, but does
  not remove all persons from Patient Count.
- No fact-to-fact, bidirectional or accidental one-to-one filter path exists.

## Solution and recovery

The [reference contract](../model/README.md), `measures.dax` and `checks.dax`
are the complete browser construction recipe; a prebound native model is not
claimed in this package. The coach must provide a separately rehearsed reference
model in the event tenant. Lab 3 can start with that model regardless of your
Lab 2 completion. A generated measure is a proposal until checked against SQL.
