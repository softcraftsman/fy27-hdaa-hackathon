"""Runtime-bound reference model, report and data agent from verified Gold metadata."""

import base64
import hashlib
import json
import math
from pathlib import Path
import re
import time
from uuid import UUID, uuid5

from fabric_bootstrap import FabricAPI, ipynb_definition


SCHEMAS = "https://developer.microsoft.com/json-schemas/fabric/item/"
NAMESPACE = UUID("551c2ed8-e156-4cea-9369-c25a0ca1ca40")


def definition(parts, format=None):
    value = {"parts": [
        {"path": name, "payload": base64.b64encode(json.dumps(content).encode()).decode(),
         "payloadType": "InlineBase64"}
        for name, content in parts.items()
    ]}
    if format:
        value["format"] = format
    return value


def model_definition(contract, workspace, lakehouse, schema):
    UUID(workspace)
    UUID(lakehouse)
    if not re.fullmatch("[a-z][a-z0-9_]*", schema):
        raise ValueError("Invalid Gold schema.")
    types = {"Int64": "int64", "String": "string", "Double": "double",
             "Decimal": "decimal", "DateTime": "dateTime", "Boolean": "boolean"}
    tables = []
    for entry in contract["tables"]:
        if not entry["include_in_model"] or entry["storage_mode"] != "directLake":
            raise ValueError("Reference model accepts only the contracted Direct Lake tables.")
        columns = []
        for field in entry["columns"]:
            if field["model_data_type"] not in types:
                raise ValueError("Unsupported Gold model column type.")
            column = {
                "name": field["name"], "dataType": types[field["model_data_type"]],
                "sourceColumn": field["source_column"], "summarizeBy": "none",
                "isHidden": field["hidden"], "description": field["description"],
            }
            if column["isHidden"]:
                column["isAvailableInMdx"] = False
            if (entry["name"] == contract["date_table"]["table"]
                    and field["name"] == contract["date_table"]["column"]):
                column["isKey"] = True
            columns.append(column)
        measures = [
            {"name": measure["name"], "expression": measure["expression"],
             "formatString": measure["format_string"], "description": measure["description"],
             "displayFolder": measure["display_folder"]}
            for measure in contract["measures"] if measure["table"] == entry["name"]
        ]
        table = {
            "name": entry["name"], "description": entry["grain"],
            "columns": columns, "measures": measures,
            "partitions": [{
                "name": entry["name"], "mode": "directLake", "source": {
                    "type": "entity", "entityName": entry["entity_name"],
                    "schemaName": schema, "expressionSource": "HDAA OneLake",
                },
            }],
        }
        if entry["name"] == contract["date_table"]["table"]:
            table["dataCategory"] = "Time"
        tables.append(table)
    for entry in contract["relationships"]:
        if (entry["cardinality"] != "oneToMany" or entry["cross_filter_direction"] != "single"
                or entry["active"] is not True):
            raise ValueError("Reference relationship contract changed; explicit model review required.")
    relationships = [{
        "name": entry["name"], "fromTable": entry["many_table"],
        "fromColumn": entry["many_column"], "toTable": entry["one_table"],
        "toColumn": entry["one_column"], "fromCardinality": "many", "toCardinality": "one",
        "crossFilteringBehavior": "oneDirection", "isActive": True,
    } for entry in contract["relationships"]]
    bim = {
        "compatibilityLevel": 1702,
        "model": {
            "culture": "en-US", "sourceQueryCulture": "en-US",
            "defaultPowerBIDataSourceVersion": "powerBI_V3", "discourageImplicitMeasures": True,
            "description": "Synthetic HDAA training; provisional clinical definitions require domain approval.",
            "expressions": [{
                "name": "HDAA OneLake", "kind": "m",
                "expression": ('let Source = AzureStorage.DataLake("https://onelake.dfs.fabric.microsoft.com/'
                               + workspace + "/" + lakehouse
                               + '", [HierarchicalNavigation=true]) in Source'),
            }],
            "tables": tables, "relationships": relationships,
        },
    }
    return definition({
        "model.bim": bim,
        "definition.pbism": {
            "$schema": SCHEMAS + "semanticModel/definitionProperties/1.0.0/schema.json",
            "version": "5.0", "settings": {"qnaEnabled": False},
        },
    }, "TMSL")


def report_definition(contract, model_id):
    UUID(model_id)
    page = "hdaa_overview"
    parts = {
        "definition.pbir": {
            "$schema": SCHEMAS + "report/definitionProperties/2.0.0/schema.json",
            "version": "4.0", "datasetReference": {
                "byConnection": {"connectionString": "semanticmodelid=" + model_id},
            },
        },
        "definition/version.json": {"version": "2.0.0"},
        "definition/report.json": {
            "$schema": SCHEMAS + "report/definition/report/3.1.0/schema.json",
            "themeCollection": {"baseTheme": {
                "name": "CY25SU12", "type": "SharedResources",
                "reportVersionAtImport": {"visual": "2.5.0", "report": "3.1.0", "page": "2.3.0"},
            }},
            "resourcePackages": [{"name": "SharedResources", "type": "SharedResources", "items": [
                {"name": "CY25SU12", "path": "BaseThemes/CY25SU12.json", "type": "BaseTheme"},
            ]}],
            "settings": {"defaultFilterActionIsDataFilter": True, "useEnhancedTooltips": True},
        },
        "definition/pages/pages.json": {
            "$schema": SCHEMAS + "report/definition/pagesMetadata/1.0.0/schema.json",
            "pageOrder": [page], "activePageName": page,
        },
        "definition/pages/" + page + "/page.json": {
            "$schema": SCHEMAS + "report/definition/page/2.0.0/schema.json",
            "name": page, "displayName": "Synthetic care quality - provisional definitions",
            "displayOption": "FitToPage", "height": 900, "width": 1280,
        },
    }
    measures = {entry["name"]: entry for entry in contract["measures"]}
    names = ["Patient Count", "HbA1c Control", "30-Day Readmission Rate",
             "Encounter Count", "Average LOS"]
    for number, name in enumerate(names):
        measure = measures[name]
        field = {"Measure": {"Expression": {"SourceRef": {"Entity": measure["table"]}},
                              "Property": name}}
        x = 60 + (number % 3) * 400
        y = 60 if number < 3 else 560
        visual = {
            "$schema": SCHEMAS + "report/definition/visualContainer/2.0.0/schema.json",
            "name": "kpi_" + str(number), "position": {
                "x": x, "y": y, "z": number, "width": 360, "height": 180, "tabOrder": number,
            },
            "visual": {
                "visualType": "card",
                "query": {"queryState": {"Values": {"projections": [{
                    "field": field, "queryRef": measure["table"] + "." + name,
                }]}}},
                "drillFilterOtherVisuals": True,
            },
        }
        parts[f"definition/pages/{page}/visuals/kpi_{number}/visual.json"] = visual
    for number, (table, column) in enumerate([("dim_patient", "age_band"), ("dim_date", "calendar_year")]):
        name = "slicer_" + str(number)
        field = {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": column}}
        parts[f"definition/pages/{page}/visuals/{name}/visual.json"] = {
            "$schema": SCHEMAS + "report/definition/visualContainer/2.0.0/schema.json",
            "name": name, "position": {
                "x": 60 + number * 400, "y": 300, "z": number + 5,
                "width": 360, "height": 200, "tabOrder": number + 5,
            },
            "visual": {"visualType": "slicer", "query": {"queryState": {"Values": {
                "projections": [{"field": field, "queryRef": table + "." + column}],
            }}}, "drillFilterOtherVisuals": True},
        }
    return definition(parts, "PBIR")


def agent_definition(contract, workspace, model_id, model_name, instructions):
    UUID(workspace)
    UUID(model_id)
    if not instructions.strip():
        raise ValueError("Agent instructions must be supplied.")
    datasource = {
        "$schema": SCHEMAS + "dataAgent/definition/dataSource/1.0.0/schema.json",
        "artifactId": model_id, "workspaceId": workspace, "displayName": model_name,
        "type": "semantic_model", "userDescription": "Verified synthetic HDAA Gold KPI model.",
        "dataSourceInstructions": (
            "Use explicit model measures for KPI answers. Never infer causality, recommend care, "
            "or return person-level records. Explain the as-of snapshot and missing-result denominator."
        ),
    }
    questions = {
        "Patient Count": "How many synthetic patients are in this release?",
        "HbA1c Control": "What proportion of eligible adult T2D patients have controlled HbA1c?",
        "30-Day Readmission Rate": "What is the eligible 30-day inpatient readmission rate?",
        "Average LOS": "What is the average length of completed inpatient episodes?",
    }
    measures = {entry["name"] for entry in contract["measures"]}
    if not set(questions).issubset(measures):
        raise ValueError("Agent examples refer to missing model measures.")
    shots = {
        "$schema": SCHEMAS + "dataAgent/definition/fewShots/1.0.0/schema.json",
        "fewShots": [{"id": str(uuid5(NAMESPACE, "agent-" + name)), "question": question,
                     "query": 'EVALUATE ROW("Value", [' + name + "])"}
                    for name, question in questions.items()],
    }
    parts = {
        "Files/Config/data_agent.json": {
            "$schema": SCHEMAS + "dataAgent/definition/dataAgent/2.1.0/schema.json",
        },
    }
    prefix = "Files/Config/draft"
    parts[prefix + "/stage_config.json"] = {
        "$schema": SCHEMAS + "dataAgent/definition/stageConfiguration/1.0.0/schema.json",
        "aiInstructions": instructions,
    }
    parts[prefix + "/semantic_model-HDAA/datasource.json"] = datasource
    parts[prefix + "/semantic_model-HDAA/fewshots.json"] = shots
    return definition(parts)


def powerbi_request(method, workspace, path, token_provider, body=None):
    import requests

    UUID(workspace)
    if not re.fullmatch(
        r"/datasets/[0-9a-fA-F-]{36}/(?:executeQueries|refreshes(?:/[0-9a-fA-F-]{36})?)", path
    ):
        raise ValueError("Power BI request outside the expected dataset scope.")
    url = "https://api.powerbi.com/v1.0/myorg/groups/" + workspace + path
    response = requests.request(method, url, headers={
        "Authorization": "Bearer " + token_provider(), "Content-Type": "application/json",
    }, json=body, timeout=120, allow_redirects=False)
    if response.status_code not in {200, 202}:
        raise RuntimeError(
            f"Power BI HTTP {response.status_code}; inspect licensing/credentials in the portal. "
            "No credential or permission changes were attempted."
        )
    return response


def validate_model(spark, gold, workspace, model_id, token_provider):
    expected = "https://api.powerbi.com/v1.0/myorg/groups/" + workspace
    history = powerbi_request("GET", workspace, f"/datasets/{model_id}/refreshes", token_provider).json()
    active = [entry for entry in history.get("value", [])
              if entry.get("status") in {"Unknown", "NotStarted", "InProgress"}]
    if len(active) > 1:
        raise RuntimeError("Multiple model refreshes are active; explicit review required.")
    if active:
        refresh_path = f"/datasets/{model_id}/refreshes/" + str(UUID(active[0]["requestId"]))
    else:
        refresh = powerbi_request("POST", workspace, f"/datasets/{model_id}/refreshes",
                                  token_provider, {"type": "full", "commitMode": "transactional"})
        location = refresh.headers.get("Location", "")
        if not location.startswith(expected + f"/datasets/{model_id}/refreshes/"):
            raise RuntimeError("Refresh did not return an owned operation URL; inspect the model in the portal.")
        refresh_path = location.removeprefix(expected)
    for _ in range(60):
        time.sleep(10)
        state = powerbi_request("GET", workspace, refresh_path, token_provider).json()
        if state.get("status") == "Completed":
            break
        if state.get("status") in {"Failed", "Cancelled", "Disabled"}:
            raise RuntimeError("Model refresh failed; configure credentials in the portal, do not retry-loop.")
    else:
        raise TimeoutError("Model refresh remains pending; no duplicate refresh was issued.")
    names = ["Patient Count", "Encounter Count", "30-Day Readmission Rate", "HbA1c Control", "Average LOS"]
    query = "EVALUATE ROW(" + ", ".join(
        '"' + name + '", [' + name + "]" for name in names
    ) + ")"
    result = powerbi_request(
        "POST", workspace, f"/datasets/{model_id}/executeQueries", token_provider,
        {"queries": [{"query": query}], "serializerSettings": {"includeNulls": True}},
    ).json()
    if result.get("error") or len(result.get("results", [])) != 1:
        raise RuntimeError("Model measure execution returned an error.")
    rows = result["results"][0].get("tables", [{}])[0].get("rows", [])
    if len(rows) != 1 or set(rows[0]) != {"[" + name + "]" for name in names}:
        raise RuntimeError("Expected exactly one aggregate KPI result.")
    schema = gold["schema"]
    if not re.fullmatch("[a-z][a-z0-9_]*", schema):
        raise ValueError("Invalid Gold schema.")
    patient_count = spark.table(schema + ".dim_patient").count()
    encounter_count = spark.table(schema + ".fact_encounter").count()
    reference = spark.sql(f"""
      SELECT
        (SELECT SUM(readmitted_flag) / NULLIF(SUM(eligible_flag), 0)
         FROM {schema}.fact_inpatient_episode) AS readmission,
        (SELECT SUM(controlled_flag) / NULLIF(SUM(eligible_flag), 0)
         FROM {schema}.fact_diabetes) AS control,
        (SELECT AVG(los_days) FROM {schema}.fact_inpatient_episode) AS los
    """).collect()[0]
    expected_values = [patient_count, encounter_count, reference["readmission"],
                       reference["control"], reference["los"]]
    checks = {}
    for name, value in zip(names, expected_values):
        actual = rows[0].get("[" + name + "]")
        checks[name] = ((actual is None and value is None)
                        or actual is not None and value is not None
                        and math.isclose(float(actual), float(value), rel_tol=1e-12, abs_tol=1e-12))
    if not all(checks.values()):
        raise RuntimeError("Semantic KPI measures do not match independent Gold aggregates.")
    return checks


def contains_definition(actual, expected):
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            return False
        defaults = {"isActive": True, "isHidden": False, "fromCardinality": "many",
                    "toCardinality": "one", "crossFilteringBehavior": "oneDirection",
                    "summarizeBy": "none", "isAvailableInMdx": True}
        return all(contains_definition(actual.get(key, defaults.get(key)), value)
                   for key, value in expected.items())
    if isinstance(expected, list):
        if not isinstance(actual, list) or len(actual) != len(expected):
            return False
        if expected and all(isinstance(item, dict) and "name" in item for item in expected):
            if not all(isinstance(item, dict) and "name" in item for item in actual):
                return False
            named = {item["name"]: item for item in actual}
            return len(named) == len(actual) and all(
                item["name"] in named and contains_definition(named[item["name"]], item) for item in expected
            )
        return all(contains_definition(item, value) for item, value in zip(actual, expected))
    if isinstance(expected, str):
        if isinstance(actual, list) and all(isinstance(line, str) for line in actual):
            actual = "\n".join(actual)
        return isinstance(actual, str) and actual.strip() == expected.strip()
    return actual == expected


def ensure_reference(api, name, kind, collection, payload):
    item = api.ensure_item(name, kind, collection, {"definition": payload})
    parts = read_reference_parts(api, item, collection, payload.get("format"))
    for part in payload["parts"]:
        expected = json.loads(base64.b64decode(part["payload"], validate=True))
        if part["path"] not in parts or not contains_definition(parts[part["path"]], expected):
            raise RuntimeError("Reference definition readback differs from this release; no overwrite attempted.")
    return item


def read_reference_parts(api, item, collection, format=None):
    prefix = f"/workspaces/{api.workspace}/{collection}/{item['id']}/getDefinition"
    if format:
        prefix += "?format=" + format
    result = api.complete(api.request("POST", prefix))
    returned = result.get("definition", {}).get("parts", [])
    return {part["path"]: json.loads(base64.b64decode(part["payload"], validate=True))
            for part in returned if part.get("payloadType") == "InlineBase64"
            and part["path"].endswith((".json", ".bim", ".pbism", ".pbir", ".ipynb"))}


def publish_agent(api, item, payload):
    expected = {
        part["path"].replace("/draft/", "/published/"):
            json.loads(base64.b64decode(part["payload"], validate=True))
        for part in payload["parts"] if "/draft/" in part["path"]
    }
    if "Files/Config/published/stage_config.json" not in expected:
        raise ValueError("Agent publication requires a complete draft configuration.")

    def matches(parts):
        return all(name in parts and contains_definition(parts[name], content)
                   for name, content in expected.items())

    current = read_reference_parts(api, item, "dataAgents")
    if matches(current):
        return "REUSED"
    description = "HDAA synthetic training reference; provisional KPI definitions."
    result = api.request(
        "POST", f"/workspaces/{api.workspace}/dataAgents/{item['id']}/staging/publish",
        {"publishedDescription": description}, expected=(200,),
    ).json()
    if result.get("publishedDescription") != description:
        raise RuntimeError("Data agent publish response did not confirm this release.")
    if not matches(read_reference_parts(api, item, "dataAgents")):
        raise RuntimeError("Published data agent configuration failed readback verification.")
    return "PUBLISHED"


def publish_references(spark, gold, workspace, lakehouse, token_provider, instructions,
                       output="/lakehouse/default/Files/r-compat/references.json",
                       lab_sources=None, lab_binding=None):
    if gold.get("status") != "PASS":
        raise ValueError("Reference artifacts require reconciled Gold.")
    api = FabricAPI(workspace, lambda: token_provider("pbi"), default_skill="semantic-model-authoring")
    contract = gold["model_contract"]
    model_payload = model_definition(contract, workspace, lakehouse, gold["schema"])
    identity = hashlib.sha256(json.dumps(model_payload, sort_keys=True).encode()).hexdigest()
    name = "HDAA_KPIs_" + identity[:12]
    report = {"status": "RUNNING", "stage": "model", "definition_sha256": identity,
              "clinical_readiness": "PROVISIONAL_DOMAIN_REVIEW_REQUIRED",
              "participant_rehearsal": "NOT_VERIFIED"}
    path = Path(output)

    def save():
        path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    save()
    try:
        if lab_sources is not None:
            from hdaa_lab_assets import lab_documents

            report["stage"] = "lab_notebooks"
            report["lab_notebooks"] = {}
            save()
            lab_api = FabricAPI(workspace, lambda: token_provider("pbi"))
            documents = lab_documents(lab_sources, lab_binding)
            if not documents or set(documents) != set(lab_sources):
                raise ValueError("Every bundled lab notebook must produce a deployable document.")
            for display_name, document in documents.items():
                lab_payload = ipynb_definition(document)
                lab_hash = hashlib.sha256(json.dumps(lab_payload, sort_keys=True).encode()).hexdigest()
                notebook = ensure_reference(lab_api, display_name + "_" + lab_hash[:8], "Notebook",
                                            "notebooks", lab_payload)
                report["lab_notebooks"][display_name] = notebook["id"]
                save()
            report["stage"] = "model"
            save()
        model = ensure_reference(api, name, "SemanticModel", "semanticModels", model_payload)
        report["semantic_model"] = model["id"]
        report["stage"] = "model_measure_validation"
        save()
        report["measure_checks"] = validate_model(
            spark, gold, workspace, model["id"], lambda: token_provider("pbi")
        )
        report["stage"] = "report"
        save()
        visual_payload = report_definition(contract, model["id"])
        visual_hash = hashlib.sha256(json.dumps(visual_payload, sort_keys=True).encode()).hexdigest()
        visual = ensure_reference(api, name + "_Report_" + visual_hash[:8], "Report", "reports",
                                  visual_payload)
        report["report"] = visual["id"]
        report["report_browser_rendering"] = "NOT_VERIFIED"
        report["stage"] = "agent"
        save()
        agent_payload = agent_definition(contract, workspace, model["id"], name, instructions)
        agent_hash = hashlib.sha256(json.dumps(agent_payload, sort_keys=True).encode()).hexdigest()
        agent = ensure_reference(api, name + "_Agent_" + agent_hash[:8], "DataAgent", "dataAgents",
                                 agent_payload)
        report["data_agent"] = agent["id"]
        report["stage"] = "agent_publish"
        save()
        report["agent_publish"] = publish_agent(api, agent, agent_payload)
        report["agent_conversation_checks"] = "NOT_VERIFIED"
        report["status"] = "PASS"
        report["stage"] = "complete"
        report["limitation"] = (
            "Reference artifacts and independent KPI comparisons only; browser rendering, "
            "agent conversations, participant access/concurrency and clinical approval are separate gates."
        )
        save()
        return report
    except (RuntimeError, ValueError, TimeoutError, OSError) as error:
        report["status"] = "FAIL"
        report["error_class"] = type(error).__name__
        save()
        raise
