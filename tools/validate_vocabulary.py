"""Inspect an Athena archive locally, emitting schemas and aggregates only."""

import argparse
from collections import Counter
from datetime import datetime, timezone
import csv
import hashlib
import io
import json
from pathlib import Path
import re
import zipfile


COLUMNS = {
    "concept": "concept_id concept_name domain_id vocabulary_id concept_class_id standard_concept concept_code valid_start_date valid_end_date invalid_reason",
    "vocabulary": "vocabulary_id vocabulary_name vocabulary_reference vocabulary_version vocabulary_concept_id",
    "concept_ancestor": "ancestor_concept_id descendant_concept_id min_levels_of_separation max_levels_of_separation",
    "concept_relationship": "concept_id_1 concept_id_2 relationship_id valid_start_date valid_end_date invalid_reason",
    "relationship": "relationship_id relationship_name is_hierarchical defines_ancestry reverse_relationship_id relationship_concept_id",
    "concept_synonym": "concept_id concept_synonym_name language_concept_id",
    "domain": "domain_id domain_name domain_concept_id",
    "concept_class": "concept_class_id concept_class_name concept_class_concept_id",
    "drug_strength": "drug_concept_id ingredient_concept_id amount_value amount_unit_concept_id numerator_value numerator_unit_concept_id denominator_value denominator_unit_concept_id box_size valid_start_date valid_end_date invalid_reason",
}
REFERENCES = {
    "vocabulary": (4,),
    "concept_ancestor": (0, 1),
    "concept_relationship": (0, 1),
    "relationship": (5,),
    "concept_synonym": (0, 2),
    "domain": (2,),
    "concept_class": (2,),
    "drug_strength": (0, 1, 3, 5, 7),
}
CORE_VOCABULARIES = {"SNOMED", "LOINC", "RxNorm", "CVX", "UCUM", "None"}


class InspectionError(Exception):
    pass


def converter_requirements(source):
    folder = source / "inst" / "sql" / "sql_server" / "cdm_version" / "v540"
    sql_files = sorted(folder.glob("insert_*.sql"))
    if not sql_files:
        raise InspectionError("Pinned converter SQL files were not found.")
    ids = set()
    vocabularies = set()
    for path in sql_files:
        sql = re.sub(r"--[^\n]*|/\*.*?\*/", "", path.read_text(encoding="utf-8"), flags=re.S)
        vocabularies.update(re.findall(r"vocabulary_id\s*=\s*'([^']+)'", sql, re.I))
        for values in re.findall(r"vocabulary_id\s+in\s*\(([^)]+)\)", sql, re.I):
            vocabularies.update(re.findall(r"'([^']+)'", values))
        for match in re.finditer(
            r"\b(?:then|else)\s+(\d{3,})\b|(?<![\w.])(\d{3,})\s+(?:as\s+)?[a-z_]*concept_id\b|concept_id\s*=\s*(\d{3,})",
            sql, re.I,
        ):
            ids.add(int(next(value for value in match.groups() if value)))
    return ids, vocabularies, len(sql_files)


def read_rows(bundle, entry, table):
    with bundle.open(entry) as stream:
        with io.TextIOWrapper(stream, encoding="utf-8-sig", newline="") as text:
            rows = csv.reader(text, delimiter="\t")
            header = next(rows, None)
            if header is None or [value.lower() for value in header] != COLUMNS[table].split():
                raise InspectionError(f"Unexpected column schema in {table}.")
            for number, row in enumerate(rows, start=2):
                if len(row) != len(header):
                    raise InspectionError(f"Unexpected column count in {table} at record {number}.")
                yield row


def integer(value, table):
    try:
        return int(value)
    except ValueError:
        raise InspectionError(f"Invalid integer identifier in {table}; value withheld.") from None


def inspect(archive, source, report_path):
    required_ids, used_vocabularies, sql_count = converter_requirements(source)
    report = {
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "archive_bytes": archive.stat().st_size,
        "converter_commit": "9ee6eb1b933c70af7b80711332aa92327af1f7c5",
        "converter_sql_files_inspected": sql_count,
        "tables": {},
        "issues": [],
        "reference_gaps": [],
        "limitations": [
            "Vocabulary/source-code coverage for a generated population is a separate check.",
            "Numeric SQL-literal checks are a conservative static scan, not proof of clinical ETL correctness.",
        ],
    }

    def save():
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    with archive.open("rb") as stream:
        report["sha256"] = hashlib.file_digest(stream, "sha256").hexdigest()
    save()
    with zipfile.ZipFile(archive) as bundle:
        entries = [entry for entry in bundle.infolist() if not entry.is_dir()]
        selected = {}
        for table in COLUMNS:
            matches = [
                entry for entry in entries
                if entry.filename.replace("\\", "/").rsplit("/", 1)[-1].lower() == table + ".csv"
            ]
            if len(matches) != 1:
                raise InspectionError(f"Missing or ambiguous {table} table.")
            selected[table] = matches[0]
        concept_ids = set()
        duplicates = 0
        vocabulary_counts = Counter()
        scenario_ids = set()
        valid_scenario_ids = set()
        rows = 0
        for row in read_rows(bundle, selected["concept"], "concept"):
            rows += 1
            concept_id = integer(row[0], "concept")
            if concept_id in concept_ids:
                duplicates += 1
            concept_ids.add(concept_id)
            vocabulary_counts[row[3]] += 1
            if (row[3] == "LOINC" and row[6] in {"4548-4", "17856-6"}) or (
                row[3] == "SNOMED" and row[6] == "44054006"
            ):
                scenario_ids.add(concept_id)
                if row[5] == "S" and not row[9]:
                    valid_scenario_ids.add(concept_id)
        report["tables"]["concept"] = {
            "rows": rows, "duplicate_primary_keys": duplicates, "crc": "PASS",
        }
        report["converter_literal_concepts"] = {
            "referenced_count": len(required_ids),
            "present_count": len(required_ids & concept_ids),
            "missing_count": len(required_ids - concept_ids),
        }
        report["core_vocabulary_concept_counts"] = {
            key: vocabulary_counts[key] for key in sorted(CORE_VOCABULARIES)
        }
        report["converter_other_vocabulary_concept_counts"] = {
            key: vocabulary_counts[key] for key in sorted(used_vocabularies - CORE_VOCABULARIES)
        }
        report["scenario_reference_concepts"] = {
            "present_count": len(scenario_ids), "valid_standard_count": len(valid_scenario_ids),
        }
        if duplicates:
            report["issues"].append("Concept primary keys are not unique.")
        if required_ids - concept_ids:
            report["issues"].append("Some statically referenced converter concept IDs are absent.")
        if any(not vocabulary_counts[key] for key in CORE_VOCABULARIES):
            report["issues"].append("At least one core converter vocabulary has no concepts.")
        save()
        print(json.dumps({"check": "concept_scan", "rows": rows,
                          "missing_converter_literal_count": len(required_ids - concept_ids)}), flush=True)
        mapped_scenario_ids = set()
        for table in COLUMNS:
            if table == "concept":
                continue
            row_count = 0
            missing_references = Counter()
            version_metadata = {}
            columns = COLUMNS[table].split()
            for row in read_rows(bundle, selected[table], table):
                row_count += 1
                for index in REFERENCES[table]:
                    if row[index]:
                        identifier = integer(row[index], table)
                        if identifier != 0 and identifier not in concept_ids:
                            missing_references[columns[index]] += 1
                if table == "concept_relationship":
                    if (row[2] == "Maps to" and not row[5]
                            and int(row[0]) in scenario_ids and int(row[1]) in concept_ids):
                        mapped_scenario_ids.add(int(row[0]))
                if table == "vocabulary" and row[0] in CORE_VOCABULARIES | {"ICD10CM", "HCPCS"}:
                    version_metadata[row[0]] = row[3]
            profile = {"rows": row_count, "crc": "PASS",
                       "missing_concept_reference_counts": dict(missing_references)}
            report["tables"][table] = profile
            if missing_references:
                report["reference_gaps"].append(table)
            if table == "vocabulary":
                report["vocabulary_release_metadata"] = version_metadata
            save()
            print(json.dumps({"check": "table_scan", "table": table, **profile}), flush=True)
        selected_names = {entry.filename for entry in selected.values()}
        for entry in entries:
            if entry.filename not in selected_names:
                with bundle.open(entry) as stream:
                    while stream.read(8 * 1024 * 1024):
                        pass
        report["archive_crc"] = "PASS"
        report["archive_files_verified"] = len(entries)
        report["scenario_reference_concepts"]["with_active_maps_to_count"] = len(mapped_scenario_ids)
        report["status"] = (
            "FAIL" if report["issues"] else
            "REVIEW_REQUIRED" if report["reference_gaps"] else "PASS"
        )
        report["completed_utc"] = datetime.now(timezone.utc).isoformat()
        save()
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--converter-source", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    args = parser.parse_args()
    try:
        report = inspect(args.archive, args.converter_source, args.report)
    except (InspectionError, OSError, UnicodeError, csv.Error, zipfile.BadZipFile) as error:
        failure = {"status": "FAIL", "error_type": type(error).__name__,
                   "detail": str(error) if isinstance(error, InspectionError) else "Inspection failed; raw data and exception text withheld."}
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.with_suffix(".failure.json").write_text(json.dumps(failure, indent=2), encoding="utf-8")
        print(json.dumps(failure), flush=True)
        return 1
    print(json.dumps({"check": "vocabulary_validation", "status": report["status"],
                      "archive_crc": report["archive_crc"], "issues": report["issues"],
                      "release_metadata": report.get("vocabulary_release_metadata", {})}), flush=True)
    return 0 if report["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
