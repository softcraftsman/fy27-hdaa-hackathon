import csv
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from merge_vocabulary_exports import fingerprint
from prepare_vocabulary_for_r import prepare, validate_profile
from validate_vocabulary import COLUMNS, InspectionError


class VocabularyPreparationTests(unittest.TestCase):
    def fixture(self, root):
        source = root / "source"
        source.mkdir()
        tables = {}
        for table, columns in COLUMNS.items():
            path = source / (table.upper() + ".csv")
            with path.open("w", encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
                writer.writerow(columns.split())
                if table == "concept_synonym":
                    writer.writerows([
                        ("1", "x" * 999 + '"', "2"),
                        ("2", '"leading", "quoted"\ttext\nwith\\backslash ', "2"),
                        ("3", "\u00e9 and \U0001f600", "2"),
                    ])
                    rows = 3
                elif table == "concept_relationship":
                    writer.writerow(["1", "2", 'Maps "to"', "20200101", "20991231", ""])
                    rows = 1
                else:
                    writer.writerow(["1"] * len(columns.split()))
                    rows = 1
            tables[table] = {"output_rows": rows, "bytes": path.stat().st_size,
                             "sha256": fingerprint(path)}
        (source / "merge-manifest.json").write_text(json.dumps({
            "merge_status": "PASS", "clinical_readiness": "REVIEW_REQUIRED", "tables": tables,
        }))
        return source

    def test_profiles_complete_values_without_rewriting_any_input(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = self.fixture(root)
            before = {path.name: fingerprint(path) for path in source.iterdir()}
            output = root / "profile.json"
            prepare(source, output)
            profile = json.loads(output.read_text())
            with (source / "CONCEPT_SYNONYM.csv").open(encoding="utf-8", newline="") as stream:
                canonical = io.StringIO(newline="")
                writer = csv.writer(canonical, delimiter="\t", quoting=csv.QUOTE_ALL,
                                    lineterminator="\n")
                writer.writerows(csv.reader(stream, delimiter="\t"))
            self.assertEqual(profile["tables"]["concept_synonym"]["canonical_sha256"],
                             hashlib.sha256(canonical.getvalue().encode("utf-8")).hexdigest())
            self.assertEqual(profile["tables"]["concept_synonym"]["rows"], 3)
            self.assertEqual(profile["tables"]["concept_synonym"]["reader"], "readr")
            self.assertEqual(profile["tables"]["concept_ancestor"]["reader"], "fread")
            self.assertEqual(profile["tables"]["concept_relationship"]["reader"], "readr")
            self.assertEqual(before, {path.name: fingerprint(path) for path in source.iterdir()})
            tables = {name: {key: entry[key] for key in ("rows", "bytes", "sha256")}
                      for name, entry in profile["tables"].items()}
            validate_profile(profile, tables)
            profile["tables"]["concept"]["sha256"] = "0" * 64
            with self.assertRaises(InspectionError):
                validate_profile(profile, tables)

    def test_tampered_input_is_rejected_before_output_creation(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = self.fixture(root)
            (source / "CONCEPT_SYNONYM.csv").write_text("changed")
            output = root / "profile.json"
            with self.assertRaises(InspectionError):
                prepare(source, output)
            self.assertFalse(output.exists())

    def test_existing_profile_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = self.fixture(root)
            output = root / "profile.json"
            output.write_text("keep")
            with self.assertRaises(FileExistsError):
                prepare(source, output)
            self.assertEqual(output.read_text(), "keep")


if __name__ == "__main__":
    unittest.main()
