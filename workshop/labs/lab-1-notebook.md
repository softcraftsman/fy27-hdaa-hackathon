# Lab 1 — Explore OMOP and create a trustworthy cohort

**5-minute demo + 25-minute hands-on. Browser Fabric only.**
Goal: explain a standard-code cohort, verify a latest-result choice and save a
participant-local Delta table without altering the shared foundation.

## Independent start

Open the organizer-provided `HDAA Lab 1 Starter` copy in your workspace. Attach
your schema-enabled participant lakehouse. The access card supplies the shared
OMOP and Gold namespaces and frozen fingerprint. No prior lab or GitHub access
is required. If the data foundation is not released, do not Run all; use the
schema walkthrough and mark data execution blocked.

## Demo: why code, hierarchy and units matter

Find `person`, `condition_occurrence`, `measurement` and `concept` in the source
explorer. A source string `4548-4` is not sufficient: validate its standard
measurement target and UCUM percent unit. A T2D source code alone does not define
adult age, timing or follow-up. Read the three decision sections in the starter.

## Practice

1. **Minutes 0-5:** Enter source/local names from the access card. Run the guard
   cell; confirm current workspace and that source and local lakehouses differ.
   Display only source schemas/counts, not row exports to external AI tools.
2. **Minutes 5-12:** Ask Fabric Copilot (if enabled):
   > Explain an adult T2D cohort at 2026-10-01 using active standard SNOMED
   > 44054006 descendants. Explain why measurement source strings alone do not
   > establish valid standard LOINC 4548-4 mapping or UCUM percent units.
   > Use schema and code only; do not return patient records.

   Inspect the Gold contract and source R01 reference. Explain what happens to
   someone turning 18 on October 1 versus October 2.
3. **Minutes 12-18:** Complete the starter SELECT from the generated, pinned
   OMOP cohort SQL joined to the pinned people view. Compare it to shared Gold
   `fact_diabetes`. Keep all cohort people, including missing-result rows and
   ineligible rows. Include the flags and latest measurement ID; never use an
   inner join to measurement.
4. **Minutes 18-23:** Run aggregate checks. Cohort count must equal shared Gold;
   eligible <= cohort; controlled <= eligible; missing eligible results must
   remain counted in eligibility. Confirm result dates are inside the fixed
   365-day window. The solution includes a deterministic SQL audit against raw
   OMOP, not an assumption that the last displayed row is latest.
5. **Minutes 23-25:** Write a new local Delta table with `errorifexists`, reload
   it, compare count and distinct person keys. Save the notebook and note the
   source fingerprint, namespace, as-of and output name.

## Success checks

- Explain `%` versus mmol/mol and why values are not automatically converted.
- Explain latest ordering: date, timestamp NULLS LAST, measurement ID descending.
- Explain missing-result and incomplete-observation denominator treatment.
- Local output count and unique person count match the approved Gold cohort;
  no shared object changed.
- Independent R01 set differences are empty when the coach runs the frozen-source
  audit. Local unit tests are not a substitute for this runtime check.

## Solution and recovery

`notebooks\HDAA Lab 1 Solution.Notebook` contains a completed projection,
aggregate assertions and local write. Its source audit cell is read-only.
The starter deliberately stops at its TODO until completed; do not run the
solution in the shared workspace.

If blocked at five minutes, use the coach's browser solution copy and continue
Lab 2 with the shared Gold shortcuts. **Lab 2 never depends on this local table.**
Stretch: compare control among measured people with the agreed inclusive
denominator, clearly naming the alternative and showing why it differs.
