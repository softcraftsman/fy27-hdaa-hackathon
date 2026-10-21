"""Regenerate native Fabric Git notebooks/resources from canonical workshop assets."""

import json
from pathlib import Path
import uuid
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
LOGICAL_NAMESPACE = uuid.UUID("ab842725-09c6-49a0-8a60-27b740a7ec99")


def markdown(text):
    return "# MARKDOWN ********************\n\n" + "\n".join(
        "# " + line if line else "#" for line in text.strip().splitlines()) + "\n\n"


def code(text, parameters=False):
    metadata = {"language": "python", "language_group": "synapse_pyspark"}
    if parameters:
        metadata["tags"] = ["parameters"]
    return ("# CELL ********************\n\n" + text.strip() + "\n\n"
            "# METADATA ********************\n\n" +
            "\n".join("# META " + line for line in json.dumps(metadata, indent=2).splitlines())
            + "\n\n")


def notebook(name, cells, resources):
    folder = ROOT / "notebooks" / (name + ".Notebook")
    folder.mkdir(parents=True, exist_ok=True)
    platform = {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
        "metadata": {"type": "Notebook", "displayName": name,
                     "description": "Synthetic HDAA educational workshop; live validation pending."},
        "config": {"version": "2.0",
                   "logicalId": str(uuid.uuid5(LOGICAL_NAMESPACE, name))},
    }
    (folder / ".platform").write_text(json.dumps(platform, indent=2) + "\n", encoding="utf-8")
    header = ("# Fabric notebook source\n\n# METADATA ********************\n\n"
              '# META {\n# META   "kernel_info": {"name": "synapse_pyspark"},\n'
              '# META   "dependencies": {}\n# META }\n\n')
    (folder / "notebook-content.py").write_text(
        (header + "".join(cells)).rstrip() + "\n", encoding="utf-8")
    for filename, source in resources.items():
        target = folder / "Resources" / "builtin" / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(source.read_bytes())


IMPORTS = r'''
import json
from pathlib import Path
import re
import sys
import uuid
import types
import notebookutils

_hdaa_library_source = __HDAA_GOLD_SOURCE__
_hdaa_library = types.ModuleType("hdaa_gold")
exec(compile(_hdaa_library_source, "<embedded-hdaa-gold>", "exec"), _hdaa_library.__dict__)
sys.modules["hdaa_gold"] = _hdaa_library
from hdaa_gold import namespace, sql_contract, SOURCE_COLUMNS
context = notebookutils.runtime.context
current_workspace = context["currentWorkspaceName"]
local_lakehouse = context["defaultLakehouseName"]
if not current_workspace or not local_lakehouse:
    raise ValueError("Attach your schema-enabled participant Lakehouse before running.")
if context.get("defaultLakehouseWorkspaceName", current_workspace) != current_workspace:
    raise ValueError("The default Lakehouse must be in your current workspace.")
'''

PARAMS = r'''
source_workspace = ""
source_lakehouse = ""
source_omop_schema = ""
source_gold_schema = ""
local_schema = "learner"
output_table = "t2d_cohort_attempt1"
as_of = "2026-10-01"
'''

GUARD = r'''
omop = namespace((source_workspace, source_lakehouse, source_omop_schema))
shared_gold = namespace((source_workspace, source_lakehouse, source_gold_schema))
local = namespace((current_workspace, local_lakehouse, local_schema))
if (current_workspace, local_lakehouse) == (source_workspace, source_lakehouse):
    raise ValueError("Use a separate participant Lakehouse. Shared writes are forbidden.")
if not re.fullmatch(r"[a-z][a-z0-9_]*", output_table):
    raise ValueError("Use a lowercase local output table identifier.")
sealed = spark.table(shared_gold + ".`gold_build_manifest`").collect()
if len(sealed) != 1 or sealed[0]["status"] != "PASS":
    raise ValueError("Shared Gold is not a sealed PASS build.")
release = json.loads(sealed[0]["manifest_json"])
if (release["contract"]["as_of"] != as_of
        or release["contract"]["source"] !=
           [source_workspace, source_lakehouse, source_omop_schema]):
    raise ValueError("Source/as-of does not match the shared Gold contract.")
print({"source_fingerprint": release["contract"]["input_fingerprint"],
       "gold_fingerprint": release["fingerprint"], "as_of": as_of})
'''

PREPARE = r'''
spark.conf.set("spark.sql.session.timeZone", "UTC")
source_tables = {
    table: omop + f".`{table}` VERSION AS OF {int(release['contract']['delta_versions'][table])}"
    for table in SOURCE_COLUMNS
}
queries = sql_contract(source_tables, as_of)
people_view = "_hdaa_lab_people_" + uuid.uuid4().hex
spark.sql(queries["dim_patient"]).createOrReplaceTempView(people_view)
diabetes_sql = queries["fact_diabetes"].replace("{dim_patient}", f"`{people_view}`")
print(diabetes_sql)
'''

COHORT_SOLUTION = r'''
cohort_sql = f"""
SELECT d.*, p.age_band
FROM ({diabetes_sql}) d
JOIN `{people_view}` p ON p.person_id=d.person_id
"""
cohort = spark.sql(cohort_sql)
'''

CHECKS = r'''
approved = spark.table(shared_gold + ".`fact_diabetes`")
comparison = ["person_id", "measurement_id", "eligible_flag", "controlled_flag",
              "missing_result_flag", "latest_hba1c_date", "latest_hba1c_percent"]
assert cohort.count() == approved.count()
assert cohort.select("person_id").distinct().count() == cohort.count()
assert cohort.select(*comparison).exceptAll(approved.select(*comparison)).count() == 0
assert approved.select(*comparison).exceptAll(cohort.select(*comparison)).count() == 0
cohort_view = "_hdaa_lab_cohort_" + uuid.uuid4().hex
cohort.createOrReplaceTempView(cohort_view)
display(spark.sql(f"""
SELECT count(*) adult_t2d, sum(eligible_flag) eligible,
       sum(controlled_flag) controlled,
       sum(CASE WHEN eligible_flag=1 THEN missing_result_flag ELSE 0 END) missing_eligible
FROM `{cohort_view}`
"""))
assert spark.sql(f"""
SELECT count(*) FROM `{cohort_view}` WHERE controlled_flag>eligible_flag
OR latest_hba1c_date < date_sub(DATE '{as_of}',364)
OR latest_hba1c_date > DATE '{as_of}'
""").first()[0] == 0
'''

WRITE = r'''
target = local + f".`{output_table}`"
if spark.catalog.tableExists(target):
    raise ValueError("Local output exists. Choose another output_table; never overwrite.")
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {local}")
cohort.write.format("delta").mode("errorifexists").saveAsTable(target)
reloaded = spark.table(target)
assert reloaded.count() == cohort.count()
assert reloaded.select("person_id").distinct().count() == cohort.count()
spark.catalog.dropTempView(people_view)
spark.catalog.dropTempView(cohort_view)
print({"status": "PASS", "local_output": target, "cohort_rows": reloaded.count(),
       "as_of": as_of, "gold_fingerprint": release["fingerprint"]})
'''


def build():
    common = {"gold.py": ROOT / "gold.py", "hdaa_gold.py": ROOT.parent / "tools" / "hdaa_gold.py"}
    imports = IMPORTS.replace(
        "__HDAA_GOLD_SOURCE__", repr(common["hdaa_gold.py"].read_text(encoding="utf-8")))
    for solution in (False, True):
        name = "HDAA Lab 1 " + ("Solution" if solution else "Starter")
        task = COHORT_SOLUTION if solution else r'''
# Complete a SELECT from diabetes_sql joined to people_view.
# Keep every cohort row, flags, latest result and age_band; do not drop missing results.
cohort_sql = ""
if not cohort_sql.strip():
    raise NotImplementedError("Complete the cohort projection, or open the independent solution.")
cohort = spark.sql(cohort_sql)
'''
        cells = [
            markdown("""# HDAA Lab 1: a defensible adult T2D cohort
Synthetic training data; provisional domain-review choices. Local definitions only:
no live run is implied. Use a browser copy and attach your participant Lakehouse.
## WHY start with a contract?
Age, standard concepts, measurement windows and missing-result denominators change
the answer. Read GOLD-CONTRACT.md; DICOM and ontology are deferred."""),
            code(PARAMS, parameters=True), code(imports), code(GUARD),
            markdown("""## WHY pin the source and order ties?
Use the shared build's Delta versions, not an unversioned latest table.
LOINC 4548-4 must map to an active standard Measurement concept and UCUM percent.
Latest order is date, timestamp NULLS LAST, measurement ID descending. An ID is a
stable tie-break, not clinical adjudication. Alternative concept sets/conversions
need review, not a quiet change to a generated query."""),
            code(PREPARE),
            markdown("""## Construct the cohort
The printed SQL defines living adults with active standard SNOMED 44054006
descendants at 2026-10-01. Eligible people without valid results remain in the
denominator. Complete the projection below; join the people view for age_band.
Fabric Copilot may explain the schema/query without receiving clinical rows."""),
            code(task),
            markdown("""## WHY compare sets, not just counts?
Two incorrect result sets can have the same row count. Compare keys, selected
measurement IDs, flags and values against the frozen Gold release. The organizer
also runs the independent source-reconciliation.sql query (NOT EXISTS latest).
For an alternate measured-only denominator, name it separately and compare."""),
            code(CHECKS),
            markdown("""## Save only participant-local Delta
No overwrite is permitted. If the name exists, choose a new output_table.
Lab 2 uses shared Gold shortcuts and does not depend on this saved cohort.
If blocked for five minutes, use a coach solution copy and continue independently."""),
            code(WRITE),
        ]
        notebook(name, cells, common)
    notebook("HDAA Build Gold", [
        markdown("""# HDAA reusable Gold builder
Organizer/reference notebook; synthetic data only; Spark execution not yet verified.
## WHY separate source and target?
Learners have read-only shared data and a different writable local Lakehouse.
Runtime parameters avoid tenant bindings. The bootstrap adapter publish_gold has
an organizer-only same-Lakehouse/new-schema path; it is not a participant reset.
Attach the intended schema-enabled target Lakehouse before running."""),
        code(r'''
source_workspace = ""
source_lakehouse = ""
source_schema = ""
target_schema = ""
publication_manifest_path = ""
as_of = "2026-10-01"
''', parameters=True),
        code(imports),
        markdown("""## WHY require publication evidence?
A Delta table's existence is not a clinical release gate. Require publisher PASS,
counts, schemas, fingerprint and full source versions. Supply an authorized copy
of the publisher manifest, never vocabulary extracts or credentials. If absent,
stop instead of inventing an expected person count."""),
        code(r'''
from hdaa_gold import build_gold
if not publication_manifest_path:
    raise ValueError("Supply the approved publisher manifest path.")
publication = json.loads(Path(publication_manifest_path).read_text(encoding="utf-8"))
result = build_gold(
    spark,
    source=(source_workspace, source_lakehouse, source_schema),
    target=(current_workspace, local_lakehouse, target_schema),
    publication=publication, current_workspace_name=current_workspace, as_of=as_of,
)
assert result["status"] == "PASS"
print(json.dumps(result, indent=2))
'''),
        markdown("""## WHY a final manifest instead of overwriting?
Five table writes are not one transaction. Only a sealed PASS build may be
consumed. Failed schemas remain quarantined; choose a reviewed new target.
Run source R01-R04, SQL Q01-Q08 and cross-tool checks before release promotion.
This notebook does not publish permissions, a semantic model, an agent or report."""),
    ], common)
    notebook("HDAA Hack Starter", [
        markdown("""# HDAA open hack: bounded aggregate project
Synthetic/provisional; no clinical advice. No completed prior lab is required.
Use the approved reference Gold namespace and your team workspace.
## WHY narrow the project?
Pick one question with a defined grain/date role, then reuse two lab artifacts.
Choose H1-H6 in hack/README.md. DICOM, ontology and sepsis timing are not available."""),
        code(r'''
source_workspace = ""
source_lakehouse = ""
source_gold_schema = ""
''', parameters=True),
        code(imports),
        code(r'''
gold = namespace((source_workspace, source_lakehouse, source_gold_schema))
seal = spark.table(gold + ".`gold_build_manifest`").collect()
if len(seal) != 1 or seal[0]["status"] != "PASS":
    raise ValueError("Use only approved sealed Gold.")
print({"gold_fingerprint": seal[0]["fingerprint"]})
'''),
        markdown("""## Example project: missing-result transparency
Keep missing eligible people in the agreed denominator. The measured-only
statistic is an explicitly different exploratory choice, not a replacement KPI.
Ask Copilot to explain a boundary fixture, then verify the aggregate query."""),
        code(r'''
display(spark.sql(f"""
SELECT sum(eligible_flag) eligible,
       sum(CASE WHEN eligible_flag=1 THEN missing_result_flag ELSE 0 END) missing,
       sum(controlled_flag)*1.0/nullif(sum(eligible_flag),0) agreed_control
FROM {gold}.`fact_diabetes`
"""))
'''),
        markdown("""## Complete the bounded demo
Save your query/notebook locally. Add a semantic-model QA measure or a report
visual; compare it against this aggregate. Show the definition, validation and
limitation in two minutes. Never export patient rows or vocabulary into GitHub.
The bridge test-first pattern is available independently of Fabric data access."""),
    ], common)
    from tools.hdaa_gold import model_contract
    (ROOT / "model-contract.json").write_text(
        json.dumps(model_contract(), indent=2) + "\n", encoding="utf-8")
    print("Generated 4 native Fabric notebooks, 8 exact resource copies and model-contract.json.")


if __name__ == "__main__":
    build()
