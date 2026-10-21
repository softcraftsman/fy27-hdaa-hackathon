import base64
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from fabric_reference import (
    agent_definition, definition, ensure_reference, model_definition, publish_agent, publish_references,
    report_definition, validate_model,
)
from hdaa_gold import model_contract


WORKSPACE = "00000000-0000-0000-0000-000000000001"
LAKEHOUSE = "00000000-0000-0000-0000-000000000002"
MODEL = "00000000-0000-0000-0000-000000000003"
REFRESH = "00000000-0000-0000-0000-000000000004"


def unpack(value):
    return {part["path"]: json.loads(base64.b64decode(part["payload"]))
            for part in value["parts"]}


class ReferenceIntegrationTests(unittest.TestCase):
    def test_model_preserves_gold_types_and_dax_with_only_contracted_relationships(self):
        contract = model_contract()
        payload = unpack(model_definition(contract, WORKSPACE, LAKEHOUSE, "gold_test"))
        model = payload["model.bim"]["model"]
        self.assertNotIn("gold_build_manifest", [entry["name"] for entry in model["tables"]])
        self.assertEqual(len(model["relationships"]), 6)
        for relationship in model["relationships"]:
            self.assertEqual(relationship["crossFilteringBehavior"], "oneDirection")
            self.assertIn(relationship["toTable"], {"dim_patient", "dim_date"})
        actual = {measure["name"]: measure["expression"] for table in model["tables"]
                  for measure in table["measures"]}
        self.assertEqual(actual, {entry["name"]: entry["expression"] for entry in contract["measures"]})
        self.assertTrue(all(table["partitions"][0]["mode"] == "directLake" for table in model["tables"]))
        self.assertIn(LAKEHOUSE, model["expressions"][0]["expression"])
        changed = deepcopy(contract)
        changed["relationships"][0]["cross_filter_direction"] = "both"
        with self.assertRaises(ValueError):
            model_definition(changed, WORKSPACE, LAKEHOUSE, "gold_test")

    def test_report_and_agent_bind_only_to_the_resolved_model(self):
        contract = model_contract()
        report = unpack(report_definition(contract, MODEL))
        self.assertEqual(report["definition.pbir"]["datasetReference"]["byConnection"]["connectionString"],
                         "semanticmodelid=" + MODEL)
        visuals = [value for name, value in report.items() if name.endswith("/visual.json")]
        self.assertEqual(sum(entry["visual"]["visualType"] == "slicer" for entry in visuals), 2)
        agent = unpack(agent_definition(contract, WORKSPACE, MODEL, "HDAA", "Aggregate only."))
        sources = [value for name, value in agent.items() if name.endswith("/datasource.json")]
        self.assertEqual(len(sources), 1)
        self.assertTrue(all(value["artifactId"] == MODEL and value["type"] == "semantic_model"
                            and value["workspaceId"] == WORKSPACE for value in sources))
        with self.assertRaises(ValueError):
            agent_definition(contract, WORKSPACE, MODEL, "HDAA", "")

    def test_same_named_model_is_read_back_and_rejected_if_its_definition_changed(self):
        payload = model_definition(model_contract(), WORKSPACE, LAKEHOUSE, "gold_test")
        api = Mock(workspace=WORKSPACE)
        api.ensure_item.return_value = {"id": MODEL}
        api.complete.return_value = {"definition": payload}
        self.assertEqual(ensure_reference(api, "HDAA", "SemanticModel", "semanticModels", payload)["id"],
                         MODEL)
        changed = unpack(payload)
        changed["model.bim"]["model"]["tables"][0]["measures"][0]["expression"] = "0"
        changed_payload = deepcopy(payload)
        changed_payload["parts"][0]["payload"] = base64.b64encode(
            json.dumps(changed["model.bim"]).encode()
        ).decode()
        api.complete.return_value = {"definition": changed_payload}
        with self.assertRaises(RuntimeError):
            ensure_reference(api, "HDAA", "SemanticModel", "semanticModels", payload)
        self.assertNotIn("updateDefinition", str(api.mock_calls))

    def test_agent_publish_is_explicit_verified_and_reused_on_rerun(self):
        payload = agent_definition(model_contract(), WORKSPACE, MODEL, "HDAA", "Aggregate only.")
        draft = unpack(payload)
        published = {**draft, **{name.replace("/draft/", "/published/"): value
                                for name, value in draft.items() if "/draft/" in name}}
        api = Mock(workspace=WORKSPACE)
        api.complete.side_effect = [{"definition": payload}, {"definition": definition(published)}]
        api.request.return_value.json.return_value = {
            "publishedDescription": "HDAA synthetic training reference; provisional KPI definitions.",
        }
        self.assertEqual(publish_agent(api, {"id": MODEL}, payload), "PUBLISHED")
        self.assertTrue(any(call.args[1].endswith("/staging/publish") for call in api.request.call_args_list))
        api.reset_mock()
        api.complete.side_effect = [{"definition": definition(published)}]
        self.assertEqual(publish_agent(api, {"id": MODEL}, payload), "REUSED")
        self.assertFalse(any(call.args[1].endswith("/staging/publish") for call in api.request.call_args_list))

    @patch("fabric_reference.time.sleep")
    @patch("fabric_reference.powerbi_request")
    def test_model_reuses_active_refresh_and_compares_independent_aggregates(self, request, sleep):
        values = {"[Patient Count]": 20, "[Encounter Count]": 30,
                  "[30-Day Readmission Rate]": None, "[HbA1c Control]": 0.5, "[Average LOS]": 2.5}
        request.side_effect = [
            Mock(**{"json.return_value": {"value": [{"status": "Unknown", "requestId": REFRESH}]}}),
            Mock(**{"json.return_value": {"status": "Completed"}}),
            Mock(**{"json.return_value": {"results": [{"tables": [{"rows": [values]}]}]}}),
        ]
        spark = Mock()
        spark.table.return_value.count.side_effect = [20, 30]
        spark.sql.return_value.collect.return_value = [{"readmission": None, "control": 0.5, "los": 2.5}]
        checks = validate_model(spark, {"schema": "gold_test"}, WORKSPACE, MODEL, lambda: "test")
        self.assertTrue(all(checks.values()))
        self.assertFalse(any(call.args[0] == "POST" and call.args[2].endswith("/refreshes")
                             for call in request.call_args_list))
        values["[Patient Count]"] = 21
        request.side_effect = [
            Mock(**{"json.return_value": {"value": [{"status": "Unknown", "requestId": REFRESH}]}}),
            Mock(**{"json.return_value": {"status": "Completed"}}),
            Mock(**{"json.return_value": {"results": [{"tables": [{"rows": [values]}]}]}}),
        ]
        spark.table.return_value.count.side_effect = [20, 30]
        with self.assertRaises(RuntimeError):
            validate_model(spark, {"schema": "gold_test"}, WORKSPACE, MODEL, lambda: "test")

    @patch("fabric_reference.ensure_reference", side_effect=RuntimeError("Tenant feature unavailable."))
    @patch("fabric_reference.FabricAPI")
    def test_tenant_failure_persists_failed_stage_without_success_shaped_fallback(self, api, ensure):
        with tempfile.TemporaryDirectory() as temporary:
            report = Path(temporary) / "reference.json"
            with self.assertRaises(RuntimeError):
                publish_references(Mock(), {"status": "PASS", "schema": "gold_test",
                                             "model_contract": model_contract()},
                                   WORKSPACE, LAKEHOUSE, Mock(), "Instructions.", str(report))
            result = json.loads(report.read_text())
        self.assertEqual(result["status"], "FAIL")
        self.assertEqual(result["stage"], "model")
        self.assertNotIn("semantic_model", result)


if __name__ == "__main__":
    unittest.main()
