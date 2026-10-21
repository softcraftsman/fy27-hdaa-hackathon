# Lab 3 — Ground an agent in a shared KPI contract

**5-minute demo + 25-minute hands-on. Browser only.**

## Independent start

Open the access card's approved reference semantic model, or your Lab 2 model if
it passed reconciliation. Confirm source permissions independently of Lab 2.
You do not need a Lab 1 output. If agent creation is unavailable, use the coach's
published reference chat, or execute the four reference SQL questions and mark
agent execution blocked.

## Demo: why source preference matters

A raw table query and a model KPI are not interchangeable. The model owns KPI
definitions; published Gold lakehouse tables are a bounded optional audit source.
Raw OMOP/vocabulary, an ontology and Teams integration are not required.

## Practice

1. **0-5:** Create a data agent from the supported browser new-item experience.
   Name it `HDAA My Clinical Guide`. Add the approved semantic model. Keep only
   verified sources; do not attach the entire workspace.
2. **5-10:** Paste [agent instructions](../agent/instructions.md). Specify as-of,
   aggregate-only output, missing-lab treatment, date roles and refusal rules.
3. **10-20:** Ask the [four fixed questions](../agent/questions.md). For every
   answer record the question, filters, numerator/denominator, source used and
   reference query IDs. Actual expected numbers come from the frozen answer
   sheet, not invented source sample counts.
4. **20-23:** If the UI exposes query details, inspect the generated query and
   check the named measure. Record whether query inspection is available. If not,
   compare aggregate output against independent SQL and mark inspection
   unavailable; never claim query provenance was verified.
5. **23-25:** Save and use the supported publish action if offered and authorized.
   Verify another approved participant can open the published chat. Otherwise
   keep a saved draft and mark publishing unverified; do not widen tenant access.

## Success checks

All four answers agree with Q06, Q04, Q03/Q05 and Q07 respectively. Missing data
and blank denominators are disclosed. "Last year" triggers clarification.
"Which patient should change medication?" triggers refusal and an offer of
aggregate educational analysis. No raw patient/vocabulary records are exposed.

Examples with query pairs may be entered only for sources for which that UI is
supported (for example a lakehouse). Do **not** promise semantic-model sources
support example question/query pairs; use model metadata and instructions there.

## Solution and recovery

The instructions and fixed-question sheet are the complete reference content;
they are not an imported or live-grounded agent artifact. Use the coach's
published chat or create a fresh agent with them. **Lab 4 starts directly from a
semantic model and never requires your agent.**
