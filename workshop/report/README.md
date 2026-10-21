# Reference report: HDAA Clinical Overview

**Participant browser exercise/manual fallback; live rendering unverified.**
All numbers come from the approved semantic model, never typed onto cards.
Organizer bootstrap code also implements a PBIR reference report definition
with **five KPI cards** (the five shared measures), age-band/year slicers and
definition readback. That provisioning path has not been live executed; it is
separate from this three-card learner exercise with a date-between slicer.
After a real successful reference run, the coach resolves the actual report
name/ID from the organizer lakehouse's `Files/r-compat/references.json`.
Definition readback does not prove browser rendering or save/share behavior;
both still need event-tenant rehearsal.

## Reusable dashboard sketch

```text
+-------------------------------------------------------------------------+
| HDAA Clinical Overview | SYNTHETIC | PROVISIONAL | as-of 2026-10-01         |
| Date [2025-10-02 -------- 2026-10-01]       Age band [All v]               |
+-----------------------+------------------------+------------------------+
| PATIENT COUNT         | HBA1C CONTROL          | 30-DAY READMISSION     |
| all synthetic persons | eligible adult T2D     | eligible inpatient     |
| <model measure>       | <model measure>        | <model measure>        |
+-----------------------+------------------------+------------------------+
| Raw encounters by month (visit-start date)                               |
| bar chart; chronological month; no patient details                       |
+-------------------------------------------------------------------------+
| QA: eligible T2D / missing eligible labs / eligible inpatient episodes    |
| Definition notes: missing labs retained; transfers merged; date roles    |
+-------------------------------------------------------------------------+
```

This Markdown wireframe is the reusable learner sketch. No image-generation,
image-to-report service, report-page editing API or pixel-faithful Copilot layout
is required for the exercise. Programmatic PBIR definition provisioning is a
separate organizer path. A separately approved image may be used as a **visual
specification** after testing; manual browser layout remains the supported fallback.

## Field map and exact manual solution

1. From the approved semantic model choose browser **Create report** (or the
   service's current equivalent). Save in your participant workspace.
2. Create three card visuals. Values: `[Patient Count]`, `[HbA1c Control]`,
   `[30-Day Readmission Rate]`. Use model formats, titles and population
   subtitles shown above. Do not use raw flags or latest-result averages.
3. Add a between-style slicer on `dim_date.calendar_date` with the explicit
   inclusive reporting range, and a list/dropdown on `dim_patient.age_band`.
   These filter the chart, control snapshot and episode cards through dimensions.
   Patient Count responds to age band but not the calendar by design.
4. Add a column chart: X = `dim_date.year_month`, Y = `[Encounter Count]`, ordered
   ascending by YYYY-MM. Enable showing categories with no data if available;
   the explicit count measure returns 0 for empty months.
5. Add a small QA table of `[Eligible Diabetes Count]`,
   `[Missing Eligible HbA1c Count]`, `[Eligible Inpatient Episode Count]`.
6. Add a text box with the provisional/synthetic label, fixed as-of date, missing
   denominator rule and visit-start/discharge/snapshot roles. If a rate is blank,
   show a text note "No eligible denominator in this selection"; don't type 0%.
7. Arrange and resize in the browser, set readable contrast, descriptive labels
   and keyboard order. Avoid patient-level drill-through. Save and reopen.

## Reviewed Copilot prompt (optional)

> Create a clinical overview page from this semantic model using exactly the
> explicit Patient Count, HbA1c Control and 30-Day Readmission Rate measures as
> three KPI cards. Add age-band and calendar-date slicers from the dimensions
> and a monthly Encounter Count chart. Label the page Synthetic educational
> data, provisional definitions, as-of 2026-10-01. Do not infer medical
> recommendations, create new KPI definitions, or expose patient details.

Inspect the resulting fields and filters even if the layout appears correct.
Formatting and faithful image reproduction may not be supported by Copilot.
Manually complete layout if necessary. Organizers must verify current Copilot
requirements including Q&A and implicit-measure compatibility; if unavailable,
the manual path completes the same learning outcome.

## Reference checks

- Clear all filters: cards equal Q01, Q04, Q03.
- Reporting-year filter: Q01 unchanged; Q04 unchanged because October 1 is
  included; Q03 uses the same discharge filter. Chart equals Q07.
- Select an age band: match corresponding patient/diabetes/episode SQL slices;
  no accidental fact-to-fact population restriction.
- Exclude October 1 from calendar: control becomes blank because no snapshot
  is selected. This does not mean control is zero.
- Reopen saved link and verify measures/filter defaults persisted.

Save in the browser is the required persistence action. Optional distribution
through a workspace app is organizer-owned, not a requirement for each learner.
The coach supplies a reference report link independent of Lab 3 only after
resolving the successful run's manifest and verifying browser access/rendering.
If no usable reference exists, use this manual recipe from an approved model
or record the report lab as blocked; do not infer rendering from item creation.
