"""Merge Athena table exports locally, rejecting conflicting shared records."""

import argparse
from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import zipfile

from validate_vocabulary import (
    COLUMNS, CORE_VOCABULARIES, REFERENCES, InspectionError, read_rows,
)


KEYS = {
    "concept": (0,),
    "vocabulary": (0,),
    "concept_ancestor": (0, 1),
    "concept_relationship": (0, 1, 2),
    "relationship": (0,),
    "domain": (0,),
    "concept_class": (0,),
}


def key_for(table, row):
    # Synonyms and drug-strength rows have no CDM primary key; deduplicate exact rows.
    return tuple(row[index] for index in KEYS[table]) if table in KEYS else tuple(row)


def fingerprint(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def select_tables(bundle):
    selected = {}
    for table in COLUMNS:
        matches = [
            entry for entry in bundle.infolist()
            if not entry.is_dir()
            and entry.filename.replace("\\", "/").rsplit("/", 1)[-1].lower() == table + ".csv"
        ]
        if len(matches) != 1:
            raise InspectionError(f"Missing or ambiguous {table} table.")
        selected[table] = matches[0]
    return selected


def release_metadata(bundle, selected):
    return {row[0]: row[3] for row in read_rows(bundle, selected["vocabulary"], "vocabulary")}


def merge(args):
    args.output.mkdir(parents=True, exist_ok=False)
    report_path = args.output / "merge-manifest.json"
    report = {
        "status": "RUNNING",
        "started_utc": datetime.now(timezone.utc).isoformat(),
        "inputs": [],
        "tables": {},
        "issues": [],
        "limitations": [
            "This is a record-level union, not a new terminology release.",
            "Existing base-export records and their order are preserved.",
            "Cross-export overlaps are deduplicated; base-internal key uniqueness is checked only for concept.",
            "Synonyms and drug-strength records are deduplicated by complete row because CDM defines no primary key.",
            "A successful merge does not establish complete clinical mapping coverage.",
        ],
    }

    def save():
        report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    save()
    try:
        for role, path in (("base", args.base), ("supplement", args.supplement)):
            report["inputs"].append({
                "role": role, "filename": path.name,
                "bytes": path.stat().st_size, "sha256": fingerprint(path),
            })
        save()
        with zipfile.ZipFile(args.base) as base, zipfile.ZipFile(args.supplement) as supplement:
            base_tables = select_tables(base)
            added_tables = select_tables(supplement)
            base_releases = release_metadata(base, base_tables)
            added_releases = release_metadata(supplement, added_tables)
            mismatched_releases = [
                name for name in base_releases.keys() & added_releases.keys()
                if base_releases[name] != added_releases[name]
            ]
            if mismatched_releases:
                report["release_conflict_count"] = len(mismatched_releases)
                raise InspectionError("Shared vocabulary release metadata differs; merge rejected.")
            report["release_metadata"] = {**base_releases, **added_releases}
            concepts = set()
            vocabulary_counts = Counter()
            for table in COLUMNS:
                report["stage"] = table
                save()
                added = {}
                supplement_rows = 0
                for row in read_rows(supplement, added_tables[table], table):
                    supplement_rows += 1
                    key = key_for(table, row)
                    prior = added.get(key)
                    if prior is not None and prior != row:
                        raise InspectionError(f"Conflicting supplement keys in {table}; values withheld.")
                    added[key] = row
                seen = set()
                overlaps = 0
                conflicts = 0
                base_rows = 0
                output_rows = 0
                missing_references = Counter()
                columns = COLUMNS[table].split()
                path = args.output / (table.upper() + ".csv")
                with path.open("w", encoding="utf-8", newline="") as stream:
                    writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
                    writer.writerow(columns)

                    def write(row):
                        nonlocal output_rows
                        output_rows += 1
                        if table == "concept":
                            identifier = int(row[0])
                            if identifier in concepts:
                                raise InspectionError("Duplicate concept primary key; values withheld.")
                            concepts.add(identifier)
                            vocabulary_counts[row[3]] += 1
                        for index in REFERENCES.get(table, ()):
                            if row[index] and int(row[index]) != 0 and int(row[index]) not in concepts:
                                missing_references[columns[index]] += 1
                        writer.writerow(row)

                    for row in read_rows(base, base_tables[table], table):
                        base_rows += 1
                        key = key_for(table, row)
                        if key in added:
                            if added[key] != row:
                                conflicts += 1
                            else:
                                overlaps += 1
                            seen.add(key)
                        write(row)
                    if conflicts:
                        report["tables"][table] = {
                            "base_rows": base_rows, "supplement_rows": supplement_rows,
                            "conflicting_shared_keys": conflicts,
                        }
                        raise InspectionError(f"Shared records conflict in {table}; merge rejected, values withheld.")
                    for key, row in added.items():
                        if key not in seen:
                            write(row)
                report["tables"][table] = {
                    "base_rows": base_rows, "supplement_rows": supplement_rows,
                    "identical_overlap_rows": overlaps,
                    "added_rows": output_rows - base_rows, "output_rows": output_rows,
                    "conflicting_shared_keys": conflicts,
                    "missing_concept_reference_counts": dict(missing_references),
                    "bytes": path.stat().st_size, "sha256": fingerprint(path),
                    "input_table_crc": "PASS",
                }
                save()
                print(json.dumps({"table": table, **report["tables"][table]}), flush=True)
            report["core_vocabulary_concept_counts"] = {
                name: vocabulary_counts[name] for name in sorted(CORE_VOCABULARIES)
            }
            if any(not vocabulary_counts[name] for name in CORE_VOCABULARIES):
                report["issues"].append("At least one core vocabulary is still absent.")
            report["reference_gap_tables"] = [
                table for table, details in report["tables"].items()
                if details["missing_concept_reference_counts"]
            ]
            report["merge_status"] = "PASS"
            report["clinical_readiness"] = (
                "FAIL" if report["issues"] else
                "REVIEW_REQUIRED" if report["reference_gap_tables"] else "MAPPING_REVIEW_REQUIRED"
            )
            report["status"] = "FAIL" if report["issues"] else "PASS_WITH_REVIEW"
            report["stage"] = "complete"
            report["completed_utc"] = datetime.now(timezone.utc).isoformat()
            save()
            print(json.dumps({
                "merge_status": report["merge_status"],
                "clinical_readiness": report["clinical_readiness"],
                "core_vocabulary_concept_counts": report["core_vocabulary_concept_counts"],
                "reference_gap_tables": report["reference_gap_tables"],
            }), flush=True)
            return 0 if not report["issues"] else 1
    except (InspectionError, OSError, UnicodeError, csv.Error, zipfile.BadZipFile, ValueError) as error:
        report["status"] = "FAIL"
        report["error_type"] = type(error).__name__
        report["error"] = (
            str(error) if isinstance(error, InspectionError)
            else "Merge failed; raw exception values withheld."
        )
        save()
        print(json.dumps({"status": "FAIL", "stage": report.get("stage"), "error": report["error"]}), flush=True)
        return 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, required=True)
    parser.add_argument("--supplement", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.base.resolve() == args.supplement.resolve():
        parser.error("Base and supplement must be different archives.")
    return merge(args)


if __name__ == "__main__":
    raise SystemExit(main())
