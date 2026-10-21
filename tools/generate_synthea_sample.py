"""Generate a pinned synthetic proof population; emit only technical aggregates."""

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess


JAR_SHA256 = "8ba04f7d73abadd5a377e41edf24c5c83935a1cb07c6d982cd5db731ef1cf445"
CONFIG = """exporter.csv.export = true
exporter.csv.append_mode = false
exporter.fhir.export = false
exporter.hospital.fhir.export = false
exporter.practitioner.fhir.export = false
exporter.fhir_stu3.export = false
exporter.fhir_dstu2.export = false
exporter.ccda.export = false
exporter.years_of_history = 0
generate.log_patients.detail = none
"""


class SampleError(Exception):
    pass


def fingerprint(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def source_schemas(source):
    ddl = source / "inst" / "sql" / "sql_server" / "synthea_version" / "v330" / "create_synthea_tables.sql"
    sql = re.sub(r"--[^\n]*", "", ddl.read_text(encoding="utf-8"))
    tables = {}
    for name, body in re.findall(r"create\s+table\s+@synthea_schema\.(\w+)\s*\((.*?)\);", sql, re.I | re.S):
        tables[name.lower()] = [part.strip().split()[0].strip('"').lower() for part in body.split(",")]
    if not tables:
        raise SampleError("Pinned converter source schemas were not found.")
    return tables


def profile(folder, schemas):
    tables = {}
    patient_ids = set()
    diabetes_ids = set()
    hba1c_ids = set()
    hba1c_count = 0
    hba1c_numeric_count = 0
    hba1c_at_least_65 = 0
    hba1c_units = set()
    issues = []
    csv_files = sorted(folder.glob("*.csv"))
    patients = folder / "patients.csv"
    if not patients.exists():
        raise SampleError("Generator did not produce the patient CSV.")
    with patients.open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            patient_ids.add(row["Id"])
    for path in csv_files:
        table = path.stem.lower()
        rows = 0
        missing_patients = 0
        with path.open(encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            headers = reader.fieldnames or []
            normalized = [column.lower() for column in headers]
            missing = sorted(set(schemas.get(table, [])) - set(normalized))
            extra = sorted(set(normalized) - set(schemas.get(table, []))) if table in schemas else []
            for row in reader:
                rows += 1
                if None in row or any(value is None for value in row.values()):
                    raise SampleError(f"Malformed CSV record in {table}; values withheld.")
                patient = row.get("PATIENT")
                if patient and patient not in patient_ids:
                    missing_patients += 1
                if table == "conditions" and row["CODE"] == "44054006":
                    diabetes_ids.add(patient)
                if table == "observations" and row["CODE"] in {"4548-4", "17856-6"}:
                    hba1c_count += 1
                    hba1c_ids.add(patient)
                    hba1c_units.add(row["UNITS"])
                    try:
                        value = float(row["VALUE"])
                    except ValueError:
                        continue
                    hba1c_numeric_count += 1
                    if row["UNITS"] == "%" and value >= 6.5:
                        hba1c_at_least_65 += 1
        tables[table] = {
            "rows": rows, "columns": headers, "bytes": path.stat().st_size,
            "sha256": fingerprint(path), "converter_table": table in schemas,
            "missing_converter_columns": missing, "extra_exporter_columns": extra,
            "missing_patient_references": missing_patients,
        }
        if missing or extra or missing_patients:
            issues.append(f"Source schema or patient reference mismatch in {table}.")
    missing_tables = sorted(set(schemas) - set(tables))
    if missing_tables:
        issues.append("Some converter source tables were not exported.")
    coverage = {
        "unique_patients": len(patient_ids),
        "type_2_diabetes_patients": len(diabetes_ids),
        "hba1c_observations": hba1c_count,
        "hba1c_numeric_observations": hba1c_numeric_count,
        "hba1c_patients": len(hba1c_ids),
        "type_2_diabetes_patients_with_hba1c": len(diabetes_ids & hba1c_ids),
        "hba1c_percent_observations_at_least_6_5": hba1c_at_least_65,
        "hba1c_distinct_unit_count": len(hba1c_units),
    }
    if not diabetes_ids or not (diabetes_ids & hba1c_ids):
        issues.append("Sample lacks the required diabetes/HbA1c overlap.")
    return tables, coverage, issues, missing_tables


def generate(args):
    if fingerprint(args.jar) != JAR_SHA256:
        raise SampleError("Synthea JAR fingerprint does not match the recorded 3.3.0 release asset.")
    java = shutil.which("java")
    if not java:
        raise SampleError("Java is unavailable.")
    schemas = source_schemas(args.converter_source)
    args.output.mkdir(parents=True, exist_ok=False)
    config = args.output / "synthea.properties"
    config.write_text(CONFIG, encoding="ascii")
    command = [
        java, "-Xmx3g", "-jar", str(args.jar.resolve()),
        "-s", "20261109", "-cs", "20261109", "-p", str(args.population),
        "-a", "40-80", "-o", "false", "-r", "20261001", "-e", "20261001",
        "-c", str(config.resolve()),
        "--exporter.baseDirectory=" + args.output.resolve().as_posix(),
        "Massachusetts",
    ]
    report = {
        "status": "RUNNING", "started_utc": datetime.now(timezone.utc).isoformat(),
        "synthea_version": "3.3.0", "jar_sha256": JAR_SHA256,
        "population_requested": args.population, "patient_seed": 20261109,
        "clinician_seed": 20261109, "reference_date": "2026-10-01",
        "end_date": "2026-10-01", "age_range": [40, 80],
        "geography": "Massachusetts", "history_years": 0,
        "assumptions": [
            "Synthetic adult training population; cohort coverage must be measured before workshop release.",
            "Massachusetts uses the generator's default geographic data; not a conference-location decision.",
            "Full exported history is retained so observation periods are not artificially truncated.",
            "Fixed seeds and dates do not guarantee identical bytes across different Java/platform environments.",
        ],
        "command": command,
    }
    report_path = args.output / "sample-manifest.json"

    def save():
        report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    save()
    with (args.output / "generation.log").open("w", encoding="utf-8") as log:
        try:
            run = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT, timeout=1800)
        except subprocess.TimeoutExpired:
            report["status"] = "FAIL"
            report["error"] = "Generation timed out; raw logs remain local."
            save()
            raise SampleError(report["error"]) from None
    report["generator_exit_code"] = run.returncode
    if run.returncode:
        report["status"] = "FAIL"
        report["error"] = "Generator failed; raw logs remain local."
        save()
        raise SampleError(report["error"])
    tables, coverage, issues, missing_tables = profile(args.output / "csv", schemas)
    report.update(tables=tables, clinical_coverage=coverage, issues=issues,
                  missing_converter_tables=missing_tables,
                  status="FAIL" if issues else "PASS",
                  completed_utc=datetime.now(timezone.utc).isoformat())
    if not issues:
        staged = args.output / "converter-csv"
        staged.mkdir()
        for table in schemas:
            shutil.copyfile(args.output / "csv" / (table + ".csv"), staged / (table + ".csv"))
        report["converter_staging"] = "converter-csv"
    save()
    print(json.dumps({"status": report["status"], "clinical_coverage": coverage,
                      "exported_table_count": len(tables), "issues": issues,
                      "missing_converter_tables": missing_tables}), flush=True)
    return 0 if report["status"] == "PASS" else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jar", type=Path, required=True)
    parser.add_argument("--converter-source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--population", type=int, default=100)
    args = parser.parse_args()
    if args.population < 1:
        parser.error("Population must be positive.")
    try:
        return generate(args)
    except (SampleError, OSError, UnicodeError, csv.Error) as error:
        detail = str(error) if isinstance(error, SampleError) else "Local sample processing failed; exception values withheld."
        print(json.dumps({"status": "FAIL", "error_type": type(error).__name__, "detail": detail}), flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
