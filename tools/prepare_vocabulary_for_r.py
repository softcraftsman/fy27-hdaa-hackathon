"""Profile unchanged merged vocabulary for faithful, table-specific R CSV readers."""

import argparse
import csv
import json
from pathlib import Path
import re
import tempfile

from merge_vocabulary_exports import fingerprint
from validate_vocabulary import COLUMNS, InspectionError


FAST_TABLES = {"concept_ancestor", "concept_relationship", "drug_strength"}
SPECIAL_TSV = re.compile(rb'["\x00\r]|(?:\t|\n) | (?:\t|\n)')


def needs_csv_reader(path, table):
    if table not in FAST_TABLES:
        return True
    previous = b""
    with path.open("rb") as stream:
        while block := stream.read(8 * 1024 * 1024):
            if SPECIAL_TSV.search(previous + block):
                return True
            previous = block[-2:]
    return False


def canonical_profile(path, table, folder):
    columns = COLUMNS[table].split()
    maximum = {key: [0] * len(columns) for key in
               ("max_characters", "max_utf8_bytes", "max_utf16_units")}
    locations = {key: [1] * len(columns) for key in maximum}
    quoted_maximum = [0] * len(columns)
    quoted_locations = [1] * len(columns)
    rows = 0
    with tempfile.TemporaryDirectory(dir=folder) as temporary:
        canonical = Path(temporary) / "canonical.tsv"
        with path.open(encoding="utf-8-sig", newline="") as source:
            with canonical.open("w", encoding="utf-8", newline="") as destination:
                reader = csv.reader(source, delimiter="\t", strict=True)
                writer = csv.writer(destination, delimiter="\t", quoting=csv.QUOTE_ALL,
                                    lineterminator="\n")
                header = next(reader)
                if header != columns:
                    raise InspectionError("Unexpected vocabulary column schema.")
                writer.writerow(header)
                for rows, row in enumerate(reader, start=1):
                    if len(row) != len(columns) or any("\x00" in value for value in row):
                        raise InspectionError("Malformed vocabulary record; values withheld.")
                    writer.writerow(row)
                    for index, value in enumerate(row):
                        sizes = (len(value), len(value.encode("utf-8")),
                                 len(value.encode("utf-16-le")) // 2)
                        for key, size in zip(maximum, sizes):
                            if size > maximum[key][index]:
                                maximum[key][index] = size
                                locations[key][index] = rows
                        if '"' in value and len(value) > quoted_maximum[index]:
                            quoted_maximum[index] = len(value)
                            quoted_locations[index] = rows
        checksum = fingerprint(canonical)
    boundaries = sorted({1, rows, *quoted_locations,
                         *(position for positions in locations.values() for position in positions)})
    return {"rows": rows, "canonical_sha256": checksum,
            "boundary_indices": boundaries, **maximum}


def prepare(source, output):
    if output.exists():
        raise FileExistsError("Parser profile already exists.")
    manifest = json.loads((source / "merge-manifest.json").read_text(encoding="utf-8"))
    if manifest.get("merge_status") != "PASS" or set(manifest.get("tables", {})) != set(COLUMNS):
        raise InspectionError("A successful full vocabulary merge is required.")
    for table, details in manifest["tables"].items():
        path = source / (table.upper() + ".csv")
        if path.stat().st_size != details["bytes"] or fingerprint(path) != details["sha256"]:
            raise InspectionError("Vocabulary input changed; preparation rejected.")
    output.parent.mkdir(parents=True, exist_ok=True)
    profile = {"status": "PASS", "scope": "Parser contract only; live R validation required.",
               "tables": {}}
    for table, details in manifest["tables"].items():
        path = source / (table.upper() + ".csv")
        entry = {"sha256": details["sha256"], "bytes": details["bytes"],
                 "rows": details["output_rows"], "reader": "fread"}
        if needs_csv_reader(path, table):
            entry.update(canonical_profile(path, table, output.parent), reader="readr")
            if entry["rows"] != details["output_rows"] or fingerprint(path) != details["sha256"]:
                raise InspectionError("Vocabulary changed during parser profiling.")
        profile["tables"][table] = entry
    with output.open("x", encoding="utf-8") as stream:
        json.dump(profile, stream, indent=2)
    return {"status": "PASS", "scope": profile["scope"],
            "csv_reader_tables": [name for name, entry in profile["tables"].items()
                                  if entry["reader"] == "readr"]}


def validate_profile(profile, tables):
    if profile.get("status") != "PASS" or set(profile.get("tables", {})) != set(COLUMNS):
        raise InspectionError("A full successful vocabulary parser profile is required.")
    for name, expected in tables.items():
        entry = profile["tables"][name]
        if (any(entry.get(key) != expected[key] for key in ("rows", "bytes", "sha256"))
                or entry.get("reader") not in {"fread", "readr"}):
            raise InspectionError("Vocabulary parser profile does not match the inputs.")
        if entry["reader"] == "readr":
            checksum = entry.get("canonical_sha256")
            indices = entry.get("boundary_indices")
            if (not isinstance(checksum, str) or not re.fullmatch("[0-9a-f]{64}", checksum)
                    or not isinstance(indices, list) or not indices
                    or len(indices) > 4 * len(COLUMNS[name].split()) + 2
                    or any(type(index) is not int or not 1 <= index <= expected["rows"]
                           for index in indices)):
                raise InspectionError("Invalid vocabulary parser comparison metadata.")
        elif name not in FAST_TABLES:
            raise InspectionError("Text vocabulary tables require the faithful CSV reader.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True, help="New parser-profile JSON file.")
    args = parser.parse_args()
    print(json.dumps(prepare(args.source, args.output)))


if __name__ == "__main__":
    main()
