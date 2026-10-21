import argparse
import contextlib
import csv
import io
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

import merge_vocabulary_exports as merger


class MergeTests(unittest.TestCase):
    def archive(self, path, *, supplement=False, conflict=False, release="test-release"):
        tables = {name: [] for name in merger.COLUMNS}
        vocabularies = {"CVX"} if supplement else merger.CORE_VOCABULARIES - {"CVX"}
        for number, vocabulary in enumerate(sorted(merger.CORE_VOCABULARIES), start=1000):
            if vocabulary in vocabularies or vocabulary == "UCUM":
                tables["concept"].append([
                    str(number), "Changed" if conflict and vocabulary == "UCUM" else "Fixture",
                    "Observation", vocabulary, "Test", "S", "test", "20000101", "20991231", "",
                ])
        tables["vocabulary"] = [["None", "Fixture", "", release, "0"]]
        with zipfile.ZipFile(path, "w") as bundle:
            for name, rows in tables.items():
                text = io.StringIO(newline="")
                writer = csv.writer(text, delimiter="\t")
                writer.writerow(merger.COLUMNS[name].split())
                writer.writerows(rows)
                bundle.writestr(name + ".csv", text.getvalue())

    def run_merge(self, folder, *, conflict=False):
        root = Path(folder)
        base, supplement = root / "base.zip", root / "cvx.zip"
        self.archive(base)
        self.archive(supplement, supplement=True, conflict=conflict)
        output = root / "merged"
        with contextlib.redirect_stdout(io.StringIO()):
            code = merger.merge(argparse.Namespace(base=base, supplement=supplement, output=output))
        return code, output, json.loads((output / "merge-manifest.json").read_text())

    def test_union_deduplicates_shared_records_and_writes_one_header(self):
        with tempfile.TemporaryDirectory() as folder:
            code, output, report = self.run_merge(folder)
            with (output / "CONCEPT.csv").open(newline="") as stream:
                rows = list(csv.reader(stream, delimiter="\t"))
        self.assertEqual(code, 0)
        self.assertEqual(len(rows), 1 + len(merger.CORE_VOCABULARIES))
        self.assertEqual(report["tables"]["concept"]["added_rows"], 1)
        self.assertEqual(report["tables"]["concept"]["identical_overlap_rows"], 1)
        self.assertEqual(report["core_vocabulary_concept_counts"]["CVX"], 1)

    def test_conflicting_shared_record_rejects_merge(self):
        with tempfile.TemporaryDirectory() as folder:
            code, _, report = self.run_merge(folder, conflict=True)
        self.assertEqual(code, 1)
        self.assertEqual(report["status"], "FAIL")
        self.assertEqual(report["tables"]["concept"]["conflicting_shared_keys"], 1)
        self.assertNotIn("merge_status", report)

    def test_different_shared_releases_are_rejected_before_table_output(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            base, supplement = root / "base.zip", root / "cvx.zip"
            self.archive(base)
            self.archive(supplement, supplement=True, release="different-release")
            output = root / "merged"
            with contextlib.redirect_stdout(io.StringIO()):
                code = merger.merge(argparse.Namespace(base=base, supplement=supplement, output=output))
            report = json.loads((output / "merge-manifest.json").read_text())
            self.assertFalse((output / "CONCEPT.csv").exists())
        self.assertEqual(code, 1)
        self.assertEqual(report["status"], "FAIL")
        self.assertEqual(report["release_conflict_count"], 1)


if __name__ == "__main__":
    unittest.main()
