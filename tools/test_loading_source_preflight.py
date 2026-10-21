import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from validate_vocabulary import COLUMNS


class SourcePreflightTests(unittest.TestCase):
    def run_rejected_sample(self, *, extra_file=False):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            folder = root / "converter-csv"
            folder.mkdir()
            tables = {}
            for suffix in "abcdefghijklmnopqr":
                name = "fixture_" + suffix
                data = b"id\n1\n"
                (folder / (name + ".csv")).write_bytes(data)
                tables[name] = {
                    "converter_table": True, "rows": 1, "bytes": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                }
            (root / "sample-manifest.json").write_text(json.dumps({
                "status": "PASS", "synthea_version": "3.3.0", "tables": tables,
            }))
            if extra_file:
                (folder / "unexpected.csv").write_text("id\n")
            else:
                (folder / "fixture_a.csv").write_text("id\nDO_NOT_EMIT\n")
            report = root / "evidence.json"
            run = subprocess.run(
                [sys.executable, str(Path(__file__).with_name("probe_fabric_sql_loading.py")),
                 "--tenant", "00000000-0000-0000-0000-000000000001",
                 "--workspace", "00000000-0000-0000-0000-000000000002",
                 "--report", str(report), "--sample", str(root)],
                capture_output=True, text=True, timeout=30,
            )
            self.assertFalse(report.exists())
        self.assertEqual(run.returncode, 2)
        self.assertEqual(run.stdout, "")
        self.assertNotIn("DO_NOT_EMIT", run.stderr)
        return run.stderr

    def test_changed_source_is_rejected_before_authentication_or_cloud_creation(self):
        self.assertIn("Source fingerprint mismatch", self.run_rejected_sample())

    def test_unexpected_export_is_rejected_before_upload(self):
        self.assertIn("exactly the 18 supported CSVs", self.run_rejected_sample(extra_file=True))


class VocabularyPreflightTests(unittest.TestCase):
    def run_rejected_vocabulary(self, issue):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            tables = {}
            for name in COLUMNS:
                data = b"technical_fixture\n1\n"
                (root / (name.upper() + ".csv")).write_bytes(data)
                tables[name] = {"output_rows": 1, "bytes": len(data),
                                "sha256": hashlib.sha256(data).hexdigest()}
            manifest = {"merge_status": "PASS", "tables": tables}
            if issue == "tampered":
                (root / "CONCEPT.csv").write_bytes(b"WITHHELD_FIXTURE___\n")
            elif issue == "incomplete":
                del tables["concept_ancestor"]
            elif issue == "not-passed":
                manifest["merge_status"] = "FAIL"
            elif issue == "invalid-parser-proof":
                tables["concept_synonym"]["r_parser_canonical_sha256"] = "not-a-checksum"
            elif issue == "unsafe-fast-reader":
                data = b'technical_fixture\n"1"\n'
                (root / "CONCEPT_RELATIONSHIP.csv").write_bytes(data)
                tables["concept_relationship"].update(
                    bytes=len(data), sha256=hashlib.sha256(data).hexdigest()
                )
            profile_args = []
            if issue in {"profile-mismatch", "unsafe-fast-reader"}:
                entries = {
                    name: {"rows": details["output_rows"], "bytes": details["bytes"],
                           "sha256": details["sha256"],
                           "reader": ("fread" if name in {"concept_ancestor", "concept_relationship",
                                                         "drug_strength"} else "readr"),
                           "canonical_sha256": "0" * 64, "boundary_indices": [1]}
                    for name, details in tables.items()
                }
                if issue == "profile-mismatch":
                    entries["concept"]["sha256"] = "0" * 64
                profile_path = root / "parser-profile.json"
                profile_path.write_text(json.dumps({"status": "PASS", "tables": entries}))
                profile_args = ["--vocabulary-parser-profile", str(profile_path)]
            (root / "merge-manifest.json").write_text(json.dumps(manifest))
            report = root / "evidence.json"
            run = subprocess.run(
                [sys.executable, str(Path(__file__).with_name("probe_fabric_sql_loading.py")),
                 "--tenant", "00000000-0000-0000-0000-000000000001",
                 "--workspace", "00000000-0000-0000-0000-000000000002",
                 "--report", str(report), "--vocabulary", str(root), *profile_args],
                capture_output=True, text=True, timeout=30,
            )
            self.assertFalse(report.exists())
        self.assertEqual(run.returncode, 2)
        self.assertEqual(run.stdout, "")
        self.assertNotIn("WITHHELD_FIXTURE", run.stderr)
        return run.stderr

    def test_changed_vocabulary_is_rejected_before_cloud_access(self):
        self.assertIn("vocabulary", self.run_rejected_vocabulary("tampered"))

    def test_missing_full_table_is_rejected(self):
        self.assertIn("full nine-table", self.run_rejected_vocabulary("incomplete"))

    def test_failed_merge_is_rejected(self):
        self.assertIn("successful", self.run_rejected_vocabulary("not-passed"))

    def test_malformed_parser_proof_is_rejected(self):
        self.assertIn("parser verification", self.run_rejected_vocabulary("invalid-parser-proof"))

    def test_parser_profile_must_match_the_exact_vocabulary(self):
        self.assertIn("does not match", self.run_rejected_vocabulary("profile-mismatch"))

    def test_fast_reader_eligibility_is_rechecked_before_cloud_access(self):
        self.assertIn("unsafe fast reader", self.run_rejected_vocabulary("unsafe-fast-reader"))


if __name__ == "__main__":
    unittest.main()
