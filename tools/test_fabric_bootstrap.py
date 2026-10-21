import base64
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from fabric_bootstrap import configuration, fingerprint, ipynb_definition, FabricAPI


class BootstrapContractTests(unittest.TestCase):
    def config(self):
        return {"release": "workshop_v1", "vocabulary_uri":
                "abfss://00000000-0000-0000-0000-000000000001@onelake.dfs.fabric.microsoft.com/"
                "00000000-0000-0000-0000-000000000002/Files/vocabulary"}

    def test_configuration_is_external_and_rejects_secrets_or_unsafe_identifiers(self):
        self.assertEqual(configuration(self.config())["population"], 2500)
        for value in ["https://example.com/Files/vocabulary",
                      self.config()["vocabulary_uri"] + "?sig=secret"]:
            config = self.config()
            config["vocabulary_uri"] = value
            with self.assertRaises(ValueError):
                configuration(config)
        config = self.config()
        config["release"] = "DROP SCHEMA"
        with self.assertRaises(ValueError):
            configuration(config)

    def test_code_and_configuration_changes_create_isolated_builds(self):
        initial = fingerprint(configuration(self.config()), {"runtime.py": "one"})
        self.assertNotEqual(initial, fingerprint(configuration(self.config()), {"runtime.py": "two"}))
        config = self.config()
        config["population"] = 100
        self.assertNotEqual(initial, fingerprint(configuration(config), {"runtime.py": "one"}))

    def test_notebook_definition_round_trips_without_execution_outputs(self):
        document = {"cells": [], "nbformat": 4}
        definition = ipynb_definition(document)
        self.assertEqual(json.loads(base64.b64decode(definition["parts"][0]["payload"])), document)

    def test_api_refuses_cross_workspace_and_arbitrary_lro_hosts(self):
        api = FabricAPI("00000000-0000-0000-0000-000000000001", lambda: "never-used")
        for path in ["https://example.com/v1/operations/a",
                     "/workspaces/00000000-0000-0000-0000-000000000002/items"]:
            with self.assertRaises(ValueError):
                api.request("GET", path)

    @patch("requests.request")
    def test_throttling_retries_are_bounded_but_ambiguous_writes_are_not_replayed(self, request):
        sleep = Mock()
        api = FabricAPI("00000000-0000-0000-0000-000000000001",
                        lambda: "technical-test", sleep=sleep)
        rejected = Mock(status_code=429, headers={"Content-Type": "application/json", "Retry-After": "1"})
        rejected.json.return_value = {"errorCode": "CapacityLimitExceeded"}
        accepted = Mock(status_code=201)
        request.side_effect = [rejected, accepted]
        api.request("POST", "/workspaces/" + api.workspace + "/notebooks", {"displayName": "Fixture"})
        self.assertEqual(request.call_count, 2)
        sleep.assert_called_once_with(1)
        request.reset_mock()
        rejected.status_code = 503
        request.side_effect = [rejected]
        with self.assertRaises(RuntimeError):
            api.request("POST", "/workspaces/" + api.workspace + "/notebooks")
        self.assertEqual(request.call_count, 1)

    @patch("requests.request")
    def test_model_operation_polls_keep_the_original_skill_header(self, request):
        api = FabricAPI("00000000-0000-0000-0000-000000000001",
                        lambda: "technical-test", sleep=Mock())
        accepted = Mock(status_code=202, headers={
            "Location": "https://api.fabric.microsoft.com/v1/operations/technical-fixture",
        })
        accepted.request = SimpleNamespace(headers={"x-ms-fabric-skill": "semantic-model-authoring"})
        finished = Mock(status_code=200)
        finished.json.return_value = {"status": "Succeeded"}
        result = Mock(status_code=200)
        result.json.return_value = {"id": "technical-model"}
        request.side_effect = [accepted, finished, result]
        response = api.request("POST", "/workspaces/" + api.workspace + "/semanticModels")
        self.assertEqual(api.complete(response), {"id": "technical-model"})
        self.assertEqual(request.call_count, 3)
        self.assertTrue(all(call.kwargs["headers"]["x-ms-fabric-skill"] == "semantic-model-authoring"
                            for call in request.call_args_list))


if __name__ == "__main__":
    unittest.main()
