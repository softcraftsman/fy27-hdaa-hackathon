"""Publish a reconciled OMOP build without exposing source or vocabulary rows."""

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re


PARTITION_COLUMNS = {
    "concept": "concept_id",
    "concept_ancestor": "ancestor_concept_id",
    "concept_relationship": "concept_id_1",
    "concept_synonym": "concept_id",
    "drug_strength": "drug_concept_id",
}


def publication_contract(build, source, source_fingerprints):
    if (build.get("status") != "PASS"
            or build.get("cdm_version") != "5.4"
            or build.get("synthea_version") != "3.3.0"
            or build.get("clinical_readiness") != "CORE_GATES_PASSED_BROADER_REVIEW_REQUIRED"
            or source.get("status") != "PASS"):
        raise ValueError("Publication requires successful OMOP and synthetic-source core gates.")
    vocabulary = build.get("vocabulary", {})
    inputs = build.get("input_fingerprints", {})
    required_vocabulary = {
        "concept", "vocabulary", "concept_ancestor", "concept_relationship", "relationship",
        "concept_synonym", "domain", "concept_class", "drug_strength",
    }
    if set(vocabulary) != required_vocabulary or set(inputs) != required_vocabulary:
        raise ValueError("Publication requires all nine full vocabulary tables and fingerprints.")
    source_tables = source.get("synthetic_source", {}).get("tables", {})
    if len(source_tables) != 18 or set(source_fingerprints) != set(source_tables):
        raise ValueError("Publication requires fingerprints for all 18 synthetic source tables.")
    for table, details in vocabulary.items():
        if (details.get("matched") is not True
                or details.get("actual_rows") != inputs[table].get("rows")
                or details.get("expected_rows") != inputs[table].get("rows")):
            raise ValueError("Full vocabulary reconciliation is incomplete.")
    for table, details in source_tables.items():
        if (details.get("matched") is not True
                or details.get("actual_rows") != details.get("expected_rows")):
            raise ValueError("Synthetic-source reconciliation is incomplete.")
    rows = {table: details["actual_rows"] for table, details in vocabulary.items()}
    rows.update(build.get("clinical_table_rows", {}))
    if not {"person", "visit_occurrence", "condition_occurrence", "measurement"}.issubset(rows):
        raise ValueError("Required clinical tables are missing from the OMOP build.")
    for table, count in rows.items():
        if (not re.fullmatch("[a-z][a-z0-9_]*", table)
                or type(count) not in (int, float) or count < 0 or int(count) != count):
            raise ValueError("Invalid OMOP publication table metadata.")
    contract = {
        "contract_version": "hdaa-omop-core-v1", "cdm_version": build["cdm_version"],
        "synthea_version": build["synthea_version"],
        "vocabulary_inputs": inputs, "synthetic_inputs": source_fingerprints,
        "rows": {table: int(count) for table, count in rows.items()},
    }
    fingerprint = hashlib.sha256(
        json.dumps(contract, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    return contract, fingerprint


def publish_omop(spark, jdbc_url, token_provider,
                 build_dir="/lakehouse/default/Files/r-compat",
                 release_dir="/lakehouse/default/Files/hdaa-releases",
                 expected_source_fingerprints=None):
    build_dir = Path(build_dir)
    build = json.loads((build_dir / "omop.json").read_text(encoding="utf-8"))
    source = json.loads((build_dir / "sql.json").read_text(encoding="utf-8"))
    if expected_source_fingerprints is None:
        expected_source_fingerprints = source.get("source_input_fingerprints")
    if not isinstance(expected_source_fingerprints, dict) or len(expected_source_fingerprints) != 18:
        raise ValueError("Publication requires the source-load input fingerprints.")
    source_fingerprints = {}
    for table in source.get("synthetic_source", {}).get("tables", {}):
        if not re.fullmatch("[a-z][a-z0-9_]*", table):
            raise ValueError("Invalid source table name in the build report.")
        path = build_dir / "synthea" / (table + ".csv")
        with path.open("rb") as stream:
            checksum = hashlib.file_digest(stream, "sha256").hexdigest()
        source_fingerprints[table] = {"sha256": checksum, "bytes": path.stat().st_size}
    if source_fingerprints != expected_source_fingerprints:
        raise ValueError("Synthetic source fingerprints changed after the source-loading proof.")
    contract, fingerprint = publication_contract(build, source, source_fingerprints)
    schema = "omop_" + fingerprint[:12]
    release_dir = Path(release_dir)
    manifest_path = release_dir / fingerprint / "manifest.json"
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    report_path = build_dir / "publication.json"
    if manifest_path.exists():
        report = json.loads(manifest_path.read_text(encoding="utf-8"))
        if report.get("input_fingerprint") != fingerprint or report.get("contract") != contract:
            raise ValueError("Existing publication has an incompatible input contract.")
    else:
        if spark.catalog.databaseExists(schema):
            raise ValueError("Unowned publication schema exists; explicit review/reset is required.")
        report = {
            "status": "RUNNING", "schema": schema, "input_fingerprint": fingerprint,
            "contract": contract, "tables": {}, "data_kind": "SYNTHETIC_TRAINING",
            "clinical_readiness": build["clinical_readiness"],
            "published_workshop_release": False,
        }

    def save():
        text = json.dumps(report, indent=2)
        manifest_path.write_text(text, encoding="utf-8")
        report_path.write_text(text, encoding="utf-8")

    report["status"] = "RUNNING"
    report.pop("error_class", None)
    save()
    try:
        spark.conf.set("spark.sql.session.timeZone", "UTC")
        spark.conf.set("spark.sql.redaction.options.regex", "(?i)url|token|password|secret")
        spark.sql(f"CREATE SCHEMA IF NOT EXISTS `{schema}`")
        for table, expected_rows in sorted(contract["rows"].items()):
            report["stage"] = table
            save()
            target = f"`{schema}`.`{table}`"
            previous = report["tables"].get(table)
            if spark.catalog.tableExists(target):
                if previous is None or previous.get("matched") is not True:
                    raise ValueError("An unverified target table exists; explicit review/reset is required.")
                actual = spark.table(target)
                count = actual.count()
                if count != expected_rows or actual.schema.jsonValue() != previous["schema"]:
                    raise ValueError("Previously verified Delta table no longer matches its manifest.")
                previous["reused"] = True
            else:
                if previous is not None:
                    raise ValueError("A previously verified Delta table is missing.")
                access_token = token_provider("https://database.windows.net/")

                def reader(dbtable):
                    return (spark.read.format("jdbc")
                            .option("url", jdbc_url).option("dbtable", dbtable)
                            .option("driver", "com.microsoft.sqlserver.jdbc.SQLServerDriver")
                            .option("accessToken", access_token)
                            .option("fetchsize", 10000).option("queryTimeout", 1800))

                source_reader = reader("cdm." + table)
                partition = PARTITION_COLUMNS.get(table)
                if partition and expected_rows >= 1_000_000:
                    bounds = reader(
                        f"(SELECT MIN({partition}) AS low, MAX({partition}) AS high "
                        f"FROM cdm.{table}) bounds"
                    ).load().first()
                    if bounds is None or bounds["low"] is None or bounds["high"] is None:
                        raise ValueError("Nonempty vocabulary table has no partition bounds.")
                    source_reader = (source_reader.option("partitionColumn", partition)
                                     .option("lowerBound", int(bounds["low"]))
                                     .option("upperBound", int(bounds["high"]) + 1)
                                     .option("numPartitions", 4))
                frame = source_reader.load()
                expected_schema = frame.schema.jsonValue()
                for field in expected_schema["fields"]:
                    field["nullable"] = True
                frame.write.format("delta").mode("errorifexists").saveAsTable(target)
                del frame, source_reader, access_token
                actual = spark.table(target)
                count = actual.count()
                if count != expected_rows or actual.schema.jsonValue() != expected_schema:
                    raise ValueError("Published Delta row count or schema does not match SQL.")
                report["tables"][table] = {
                    "expected_rows": expected_rows, "actual_rows": count,
                    "matched": True, "schema": expected_schema, "reused": False,
                }
            save()
        hba1c = spark.table(f"`{schema}`.`measurement`").filter(
            "measurement_source_value = '4548-4'"
        ).count()
        if hba1c != build["hba1c"]["source_rows"]:
            raise ValueError("Published HbA1c count does not reconcile to the synthetic source.")
        report["hba1c_rows"] = hba1c
        report["status"] = "PASS"
        report["stage"] = "complete"
        report["completed_utc"] = datetime.now(timezone.utc).isoformat()
        save()
        current = {
            "schema": schema, "input_fingerprint": fingerprint,
            "manifest": str(manifest_path.relative_to(release_dir)),
            "status": "PASS", "published_workshop_release": False,
        }
        (release_dir / "current.json").write_text(json.dumps(current, indent=2), encoding="utf-8")
        print(json.dumps({"status": "PASS", "schema": schema,
                          "table_count": len(report["tables"]), "hba1c_rows": hba1c}))
        return report
    except Exception as error:
        diagnostic = str(error)
        if "access_token" in locals():
            diagnostic = diagnostic.replace(access_token, "[REDACTED]")
        diagnostic = re.sub(
            r"eyJ[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+", "[REDACTED]", diagnostic
        )
        (build_dir / "publication-private-diagnostic.json").write_text(
            json.dumps({"error": diagnostic[:8000]}), encoding="utf-8"
        )
        report["status"] = "FAIL"
        report["error_class"] = type(error).__name__
        save()
        current_path = release_dir / "current.json"
        if current_path.exists():
            current = json.loads(current_path.read_text(encoding="utf-8"))
            if current.get("input_fingerprint") == fingerprint:
                current["status"] = "FAIL"
                current_path.write_text(json.dumps(current, indent=2), encoding="utf-8")
        raise RuntimeError(
            "Delta publication failed; inspect publication.json stage. "
            "No new successful current-release pointer was written."
        ) from None
