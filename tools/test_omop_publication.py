import copy
from contextlib import redirect_stdout
import io
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import MagicMock

from fabric_omop_publish import publication_contract, publish_omop
from validate_vocabulary import COLUMNS


class PublicationContractTests(unittest.TestCase):
    def setUp(self):
        self.build = {
            "status": "PASS", "cdm_version": "5.4", "synthea_version": "3.3.0",
            "clinical_readiness": "CORE_GATES_PASSED_BROADER_REVIEW_REQUIRED",
            "vocabulary": {table: {"expected_rows": 1, "actual_rows": 1, "matched": True}
                           for table in COLUMNS},
            "input_fingerprints": {table: {"rows": 1, "sha256": "a" * 64, "bytes": 20}
                                   for table in COLUMNS},
            "clinical_table_rows": {table: 1 for table in
                                    ("person", "visit_occurrence", "condition_occurrence", "measurement")},
        }
        self.source = {
            "status": "PASS", "synthetic_source": {
                "tables": {"source_" + suffix: {"expected_rows": 1, "actual_rows": 1, "matched": True}
                           for suffix in "abcdefghijklmnopqr"}
            },
        }
        self.fingerprints = {
            table: {"bytes": 20, "sha256": "b" * 64}
            for table in self.source["synthetic_source"]["tables"]
        }

    def test_changed_source_invalidates_publication_identity_even_with_same_counts(self):
        _, first = publication_contract(self.build, self.source, self.fingerprints)
        changed = copy.deepcopy(self.fingerprints)
        changed["source_a"]["sha256"] = "c" * 64
        _, second = publication_contract(self.build, self.source, changed)
        self.assertNotEqual(first, second)

    def test_incomplete_vocabulary_cannot_publish(self):
        self.build["vocabulary"]["concept_ancestor"]["actual_rows"] = 0
        with self.assertRaisesRegex(ValueError, "reconciliation"):
            publication_contract(self.build, self.source, self.fingerprints)

    def test_failed_core_gates_cannot_publish(self):
        self.build["clinical_readiness"] = "CORE_GATES_PENDING"
        with self.assertRaisesRegex(ValueError, "core gates"):
            publication_contract(self.build, self.source, self.fingerprints)

    def test_missing_source_fingerprint_cannot_publish(self):
        del self.fingerprints["source_a"]
        with self.assertRaisesRegex(ValueError, "18 synthetic"):
            publication_contract(self.build, self.source, self.fingerprints)

    def staged_inputs(self, root):
        build_dir = root / "build"
        (build_dir / "synthea").mkdir(parents=True)
        build = copy.deepcopy(self.build)
        build["hba1c"] = {"source_rows": 1}
        (build_dir / "omop.json").write_text(json.dumps(build))
        source = copy.deepcopy(self.source)
        source["source_input_fingerprints"] = {}
        for table in self.fingerprints:
            data = b"technical_fixture\n1\n"
            (build_dir / "synthea" / (table + ".csv")).write_bytes(data)
            source["source_input_fingerprints"][table] = {
                "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
            }
        (build_dir / "sql.json").write_text(json.dumps(source))
        return build_dir

    def spark_double(self, *, actual_rows=1):
        spark = MagicMock()
        existing = set()
        spark.catalog.databaseExists.return_value = False
        spark.catalog.tableExists.side_effect = lambda table: table in existing
        reader = spark.read.format.return_value
        reader.option.return_value = reader
        frame = reader.load.return_value
        schema = {"type": "struct", "fields": [{"name": "id", "type": "integer",
                                               "nullable": True, "metadata": {}}]}
        frame.schema.jsonValue.side_effect = lambda: copy.deepcopy(schema)
        writer = frame.write.format.return_value
        writer.mode.return_value = writer
        writer.saveAsTable.side_effect = existing.add
        actual = spark.table.return_value
        actual.count.return_value = actual_rows
        actual.schema.jsonValue.return_value = schema
        actual.filter.return_value.count.return_value = 1
        return spark, writer

    def test_completed_publication_rerun_reuses_only_verified_tables(self):
        with tempfile.TemporaryDirectory() as directory, redirect_stdout(io.StringIO()):
            root = Path(directory)
            build_dir = self.staged_inputs(root)
            spark, writer = self.spark_double()
            release_dir = root / "releases"
            first = publish_omop(spark, "jdbc:technical-fixture", lambda _: "FIXTURE",
                                 build_dir, release_dir)
            writes = writer.saveAsTable.call_count
            second = publish_omop(spark, "jdbc:technical-fixture", lambda _: "FIXTURE",
                                  build_dir, release_dir)
            self.assertEqual(writer.saveAsTable.call_count, writes)
            self.assertEqual(first["schema"], second["schema"])
            self.assertTrue(all(table["reused"] for table in second["tables"].values()))
            self.assertEqual(json.loads((release_dir / "current.json").read_text())["status"], "PASS")

    def test_failed_reconciliation_never_activates_or_overwrites_unverified_table(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            build_dir = self.staged_inputs(root)
            spark, writer = self.spark_double(actual_rows=0)
            release_dir = root / "releases"
            for _ in range(2):
                with self.assertRaisesRegex(RuntimeError, "Delta publication failed"):
                    publish_omop(spark, "jdbc:technical-fixture", lambda _: "FIXTURE",
                                 build_dir, release_dir)
            self.assertEqual(writer.saveAsTable.call_count, 1)
            self.assertFalse((release_dir / "current.json").exists())
            self.assertEqual(json.loads((build_dir / "publication.json").read_text())["status"], "FAIL")

    def test_changed_staged_source_is_rejected_before_delta_writes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            build_dir = self.staged_inputs(root)
            (build_dir / "synthea" / "source_a.csv").write_text("changed_fixture\n")
            spark, writer = self.spark_double()
            with self.assertRaisesRegex(ValueError, "fingerprints changed"):
                publish_omop(spark, "jdbc:technical-fixture", lambda _: "FIXTURE",
                             build_dir, root / "releases")
            writer.saveAsTable.assert_not_called()


if __name__ == "__main__":
    unittest.main()
