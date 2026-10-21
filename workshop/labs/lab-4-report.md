# Lab 4 — Show three KPIs without hiding their meaning

**5-minute demo + 25-minute hands-on. Browser only.**

## Independent start

Open your reconciled semantic model or the access card's reference model with
Build access. Create a browser report in your individual workspace. Neither the
agent nor your earlier notebook is required. If you cannot author a report, use
the coach's saved reference report and perform filter/value checks; record
authoring as blocked.

## Demo: why a sketch is a specification, not a promise

Read the reusable [dashboard sketch and field map](../report/README.md).
The required cards are Patient Count, HbA1c Control and 30-Day Readmission Rate.
The cards have different clinical populations and date roles; show those labels.
Image-to-report is not a required or validated feature. The Markdown wireframe
is a reusable dashboard sketch; organizers may later supply an approved image.

## Practice

1. **0-5:** Create/save `HDAA My Clinical Overview` from the approved model.
2. **5-12:** If browser report Copilot is enabled and rehearsed, use the reviewed
   prompt in the report specification. Otherwise insert three card visuals
   manually and assign the **explicit measures**, never raw column sums.
3. **12-18:** Add age-band and date-between slicers plus the monthly Encounter
   Count chart. Use `dim_date` and `dim_patient`, not slicer columns from facts.
4. **18-23:** Set the explicit 2025-10-02 to 2026-10-01 range. Reconcile cards
   against the model and corresponding SQL; clear slicers and compare again.
   Explain why date selection does not change Patient Count.
5. **23-25:** Save/reopen. In the service, Save persists the report; Desktop's
   Publish button is not required. Share only through the coach-approved
   workspace path; app publishing is an organizer-only optional step.

## Success checks

- All three cards match model/reference queries in both contexts.
- Percentages display rates, not raw values multiplied twice; missing or blank
  denominators have an explanatory text label.
- The visible title says synthetic, provisional and as-of 2026-10-01.
- Keyboard tab order, labels and contrast are usable; no patient row details.
- The report is saved in your workspace and reopens through its browser link.

## Solution and recovery

Follow the exact manual recipe in `report\README.md` or open the independently
provisioned reference report. Copilot styling or faithful image reproduction is
not an acceptance requirement. No report-page automation API is assumed.
Continue to the code bridge using its inline fictional examples even if the
report is blocked.
