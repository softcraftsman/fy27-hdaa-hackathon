import ast
from copy import deepcopy
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

from hdaa_lab_assets import NATIVE_SOURCE_PATHS, lab_documents, native_document


ROOT = Path(__file__).resolve().parents[1]
BINDING = {
    "workspace_id": "e2fcebec-389b-4bb6-b80c-1515955137d9",
    "lakehouse_id": "07bb8971-048a-4aef-8fde-591ebd5016d4",
    "lakehouse_name": "Shared Synthetic Foundation",
    "omop_schema": "omop_aaaaaaaaaaaa",
    "gold_schema": "gold_bbbbbbbbbbbbbbbb",
    "as_of": "2026-09-30",
}


class NativeConversionTests(unittest.TestCase):
    def test_markdown_parameter_tags_and_both_magic_encodings_survive(self):
        native = '''# Fabric notebook source
# METADATA ********************
# META {"kernel_info": {"name": "synapse_pyspark"}, "dependencies": {}}
# MARKDOWN ********************
# # WHY this query?
#
# Keep the denominator.
# CELL ********************
as_of = "2026-10-01"
# METADATA ********************
# META {"language":"python","tags":["parameters"]}
# CELL ********************
# MAGIC %%sql
# MAGIC SELECT 1;
# METADATA ********************
# META {"language":"python"}
# CELL ********************
%%spark
val n = 1
'''
        document = native_document("Fixture", native)
        self.assertEqual("".join(document["cells"][0]["source"]),
                         "# WHY this query?\n\nKeep the denominator.\n")
        self.assertEqual(document["cells"][1]["metadata"]["tags"], ["parameters"])
        self.assertEqual("".join(document["cells"][2]["source"]), "%%sql\nSELECT 1;\n")
        self.assertEqual("".join(document["cells"][3]["source"]), "%%spark\nval n = 1\n")
        self.assertIsNone(document["cells"][2]["execution_count"])
        self.assertEqual(document["cells"][2]["outputs"], [])
        self.assertEqual(document["metadata"]["kernel_info"]["name"], "synapse_pyspark")
        json.dumps(document)

    def test_invalid_header_metadata_or_empty_notebook_fails_clearly(self):
        for native in ("print('not native')", "# Fabric notebook source",
                       "# Fabric notebook source\n# METADATA ***\n# META {broken}"):
            with self.subTest(native=native), self.assertRaises(ValueError):
                native_document("Fixture", native)


class SafeBindingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sources = {
            name: (ROOT / path).read_text(encoding="utf-8")
            for name, path in NATIVE_SOURCE_PATHS.items()
        }

    def params(self, document):
        return "\n".join("".join(c["source"]) for c in document["cells"]
                         if "parameters" in c["metadata"].get("tags", []))

    def test_real_four_sources_convert_without_runtime_repository_access(self):
        sources, binding = deepcopy(self.sources), deepcopy(BINDING)
        with patch.object(Path, "read_text", side_effect=AssertionError("Runtime file access")):
            documents = lab_documents(sources, binding)
        self.assertEqual(set(documents), set(NATIVE_SOURCE_PATHS))
        self.assertEqual(sources, self.sources)
        self.assertEqual(binding, BINDING)
        for document in documents.values():
            json.dumps(document)
            for cell in document["cells"]:
                if cell["cell_type"] == "code":
                    ast.parse("".join(cell["source"]))

    def test_only_read_only_hack_gets_shared_default_and_resolved_read_parameters(self):
        documents = lab_documents(self.sources, BINDING)
        for name, document in documents.items():
            dependencies = document["metadata"]["dependencies"]
            setup = document["metadata"]["hdaa_lab_assets"]
            params = self.params(document)
            if name == "HDAA Hack Starter":
                self.assertEqual(dependencies["lakehouse"]["default_lakehouse"],
                                 BINDING["lakehouse_id"])
                self.assertIn('runtime.context["currentWorkspaceName"]', params)
                self.assertFalse(setup["requires_participant_lakehouse"])
            else:
                self.assertNotIn("lakehouse", dependencies)
                self.assertIn('source_workspace = ""', params)
                self.assertTrue(setup["requires_participant_lakehouse"])
            self.assertIn(repr(BINDING["lakehouse_name"]), params)
            self.assertEqual(setup["resources_required"], [])

    def test_embedded_helper_loads_in_fresh_namespace_without_notebook_resources(self):
        documents = lab_documents(self.sources, BINDING)
        imports = next("".join(c["source"]) for c in documents["HDAA Hack Starter"]["cells"]
                       if c["cell_type"] == "code" and
                       "_hdaa_library_source =" in "".join(c["source"]))
        fake = types.ModuleType("notebookutils")
        fake.runtime = types.SimpleNamespace(context={
            "currentWorkspaceName": "Shared Workspace",
            "defaultLakehouseName": BINDING["lakehouse_name"],
            "defaultLakehouseWorkspaceName": "Shared Workspace",
        })
        prior = sys.modules.get("hdaa_gold")
        try:
            with patch.dict(sys.modules, {"notebookutils": fake}), patch.object(
                    Path, "read_text", side_effect=AssertionError("Runtime resource read")):
                scope = {}
                exec(imports, scope)
            self.assertTrue(callable(scope["sql_contract"]))
            self.assertEqual(scope["namespace"](("w","l","gold_x")), "`w`.`l`.`gold_x`")
        finally:
            if prior is not None:
                sys.modules["hdaa_gold"] = prior
            else:
                sys.modules.pop("hdaa_gold", None)

    def test_writable_outputs_and_manifest_path_stay_unbound(self):
        documents = lab_documents(self.sources, BINDING)
        params = self.params(documents["HDAA Build Gold"])
        self.assertIn('target_schema = ""', params)
        self.assertIn('publication_manifest_path = ""', params)
        self.assertIn("source_schema = 'omop_aaaaaaaaaaaa'", params)
        for name in ("HDAA Lab 1 Starter", "HDAA Lab 1 Solution"):
            params = self.params(documents[name])
            self.assertIn('local_schema = "learner"', params)
            self.assertIn('output_table = "t2d_cohort_attempt1"', params)
            self.assertIn("as_of = '2026-09-30'", params)
            self.assertIn("source_gold_schema = 'gold_bbbbbbbbbbbbbbbb'", params)

    def test_existing_shared_binding_is_removed_from_writable_notebook(self):
        sources = deepcopy(self.sources)
        sources["HDAA Lab 1 Solution"] = sources["HDAA Lab 1 Solution"].replace(
            '# META   "dependencies": {}',
            '# META   "dependencies": {"lakehouse": {"default_lakehouse":"unsafe"}}')
        documents = lab_documents(sources, BINDING)
        self.assertNotIn("lakehouse", documents["HDAA Lab 1 Solution"]["metadata"]["dependencies"])

    def test_explicit_shared_workspace_name_sets_only_source_read_parameter(self):
        documents = lab_documents(self.sources, {**BINDING, "workspace_name": "Shared Workspace"})
        for document in documents.values():
            self.assertIn("source_workspace = 'Shared Workspace'", self.params(document))

    def test_nondefault_user_values_are_not_overwritten(self):
        sources = deepcopy(self.sources)
        sources["HDAA Lab 1 Starter"] = sources["HDAA Lab 1 Starter"].replace(
            'source_gold_schema = ""', 'source_gold_schema = "gold_reviewed_choice"')
        documents = lab_documents(sources, BINDING)
        self.assertIn('source_gold_schema = "gold_reviewed_choice"',
                      self.params(documents["HDAA Lab 1 Starter"]))

    def test_injected_write_in_shared_read_only_fixture_is_rejected(self):
        sources = deepcopy(self.sources)
        sources["HDAA Hack Starter"] += "\n# CELL ********************\nframe.write.saveAsTable('x')\n"
        with self.assertRaisesRegex(ValueError, "potential write"):
            lab_documents(sources, BINDING)

    def test_stale_resource_dependent_bundle_is_rejected(self):
        sources = deepcopy(self.sources)
        sources["HDAA Build Gold"] = sources["HDAA Build Gold"].replace(
            "_hdaa_library_source", "_old_library_source")
        with self.assertRaisesRegex(ValueError, "Missing embedded"):
            lab_documents(sources, BINDING)

    def test_missing_bundle_entry_or_invalid_binding_fails_without_partial_result(self):
        with self.assertRaisesRegex(ValueError, "all four"):
            lab_documents({}, BINDING)
        for changes in ({"workspace_id":"not-an-id"}, {"omop_schema":"x; DROP SCHEMA x"},
                        {"as_of":"2026-02-30"}, {"gold_schema":"omop_a"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                lab_documents(self.sources, {**BINDING, **changes})


if __name__ == "__main__":
    unittest.main()
