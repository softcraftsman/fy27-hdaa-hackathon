import ast
import json
import unittest

from build_fabric_project import artifacts, BOOTSTRAP_ID, LAB_NAMES, native_notebook, source_bundle
from fabric_worker import worker_document


class WorkerPackagingTests(unittest.TestCase):
    def test_worker_code_is_self_contained_python_with_explicit_r_magic(self):
        document = worker_document({"release": "test", "population": 100}, {"fixture.py": "pass"},
                                   "workspace", {"id": "lakehouse", "displayName": "Test"},
                                   "jdbc:sqlserver://technical", "a" * 64)
        self.assertEqual(document["metadata"]["dependencies"]["lakehouse"]["default_lakehouse"], "lakehouse")
        for cell in document["cells"]:
            text = "".join(cell["source"])
            if cell["cell_type"] == "code" and not text.startswith("%%sparkr"):
                ast.parse(text)
            self.assertFalse(cell.get("outputs"))

    def test_pipeline_links_the_git_logical_notebook_and_passes_configuration(self):
        files = artifacts({"fabric_bootstrap.py": "pass", "fabric_worker.py": "pass"})
        pipeline = json.loads(files["HDAA Workshop Bootstrap.DataPipeline/pipeline-content.json"])
        activity = pipeline["properties"]["activities"][0]
        self.assertEqual(activity["typeProperties"]["notebookId"], BOOTSTRAP_ID)
        self.assertEqual(activity["policy"]["retry"], 0)
        self.assertIn("config_json", activity["typeProperties"]["parameters"])
        worker = pipeline["properties"]["activities"][1]
        self.assertEqual(worker["dependsOn"][0]["activity"], "Prepare_release")
        self.assertIn(".worker", worker["typeProperties"]["notebookId"]["value"])
        self.assertIn(".workspace", worker["typeProperties"]["workspaceId"]["value"])
        ast.parse(files["HDAA Bootstrap.Notebook/notebook-content.py"])

    def test_native_parameter_cell_remains_a_pipeline_parameter(self):
        value = native_notebook([("code", 'config_json = ""', True)])
        self.assertIn('{"tags":["parameters"]}', value)
        ast.parse(value)

    def test_git_bundle_contains_self_contained_deployable_lab_sources(self):
        from hdaa_lab_assets import lab_documents

        sources = source_bundle()
        native = {name.removesuffix(".native.py"): text for name, text in sources.items()
                  if name.endswith(".native.py")}
        binding = {
            "workspace_id": "00000000-0000-0000-0000-000000000001",
            "lakehouse_id": "00000000-0000-0000-0000-000000000002",
            "lakehouse_name": "HDAA_Reference", "omop_schema": "omop_fixture",
            "gold_schema": "gold_fixture", "as_of": "2026-10-01",
        }
        documents = lab_documents(native, binding)
        self.assertEqual(set(documents), set(LAB_NAMES))
        for name, document in documents.items():
            self.assertTrue(document["cells"], name)
            for cell in document["cells"]:
                if cell["cell_type"] == "code":
                    text = "".join(cell["source"])
                    if not text.startswith("%%"):
                        ast.parse(text)


if __name__ == "__main__":
    unittest.main()
