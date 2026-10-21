import contextlib
import csv
import io
from pathlib import Path
import tempfile
import unittest
import zipfile

import validate_vocabulary as validator


class VocabularyTests(unittest.TestCase):
    def inspect_fixture(self, root, *, missing_reference=False, malformed=False):
        source = root / "source"
        sql = source / "inst" / "sql" / "sql_server" / "cdm_version" / "v540"
        sql.mkdir(parents=True)
        (sql / "insert_person.sql").write_text("SELECT 1000 AS gender_concept_id;", encoding="ascii")
        rows = {name: [] for name in validator.COLUMNS}
        for number, vocabulary in enumerate(sorted(validator.CORE_VOCABULARIES), start=1000):
            rows["concept"].append([
                str(number), "Synthetic fixture", "Observation", vocabulary,
                "Test", "S", "4548-4" if vocabulary == "LOINC" else "test",
                "20000101", "20991231", "",
            ])
        loinc = next(row[0] for row in rows["concept"] if row[3] == "LOINC")
        rows["concept_relationship"] = [
            [loinc, loinc, "Maps to", "20000101", "20991231", ""]
        ]
        if missing_reference:
            rows["concept_ancestor"] = [["1000", "999999", "0", "1"]]
        if malformed:
            rows["concept_relationship"][0].pop()
        archive = root / "fixture.zip"
        with zipfile.ZipFile(archive, "w") as bundle:
            for table, values in rows.items():
                text = io.StringIO(newline="")
                writer = csv.writer(text, delimiter="\t")
                writer.writerow(validator.COLUMNS[table].split())
                writer.writerows(values)
                bundle.writestr(table.upper() + ".csv", text.getvalue())
        with contextlib.redirect_stdout(io.StringIO()):
            return validator.inspect(archive, source, root / "report.json")

    def test_active_mapping_uses_six_column_relationship_schema(self):
        with tempfile.TemporaryDirectory() as folder:
            report = self.inspect_fixture(Path(folder))
        self.assertEqual(report["status"], "PASS")
        self.assertEqual(report["archive_crc"], "PASS")
        self.assertEqual(report["scenario_reference_concepts"]["with_active_maps_to_count"], 1)

    def test_missing_concepts_require_review_not_a_clean_pass(self):
        with tempfile.TemporaryDirectory() as folder:
            report = self.inspect_fixture(Path(folder), missing_reference=True)
        self.assertEqual(report["status"], "REVIEW_REQUIRED")
        self.assertEqual(
            report["tables"]["concept_ancestor"]["missing_concept_reference_counts"],
            {"descendant_concept_id": 1},
        )

    def test_malformed_record_is_rejected_without_row_values(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(validator.InspectionError, "Unexpected column count"):
                self.inspect_fixture(Path(folder), malformed=True)


if __name__ == "__main__":
    unittest.main()
