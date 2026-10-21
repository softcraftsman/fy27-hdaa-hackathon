import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import time
from urllib.parse import urlparse
from uuid import UUID, uuid4

import requests

from validate_vocabulary import COLUMNS
from prepare_vocabulary_for_r import needs_csv_reader, validate_profile
from validate_vocabulary import InspectionError


parser = argparse.ArgumentParser(description="Fabric SQL loading and optional full OMOP validation build.")
parser.add_argument("--tenant", required=True, help="Approved target tenant UUID.")
parser.add_argument("--workspace", required=True, help="Approved existing temporary workspace UUID.")
parser.add_argument("--report", type=Path, required=True, help="New local aggregate evidence JSON path.")
parser.add_argument("--sample", type=Path, help="Optional validated Synthea 3.3.0 sample directory.")
parser.add_argument("--vocabulary", type=Path, help="Optional full merged Athena vocabulary directory.")
parser.add_argument("--convert", action="store_true", help="Convert the validated source to OMOP 5.4.")
parser.add_argument("--retain-on-success", action="store_true",
                    help="Keep successful vocabulary/conversion resources for Delta publication.")
parser.add_argument("--publish-from", type=Path,
                    help="Publish Delta from a retained, successful full OMOP evidence report.")
parser.add_argument("--publish-gold", action="store_true",
                    help="Curate and verify provisional workshop Gold after Delta publication.")
parser.add_argument("--synonym-width-only", action="store_true",
                    help="Diagnose the pinned R synonym parser without loading the vocabulary.")
parser.add_argument("--vocabulary-parser-profile", type=Path,
                    help="Fingerprint-bound reader/canonical-value profile for the vocabulary.")
parser.add_argument("--vocabulary-parser-only", action="store_true",
                    help="Verify complete CSV parsing and typed SQL boundary rows before full loading.")
args = parser.parse_args()
if args.synonym_width_only and (
    not args.vocabulary or args.sample or args.convert or args.retain_on_success or args.publish_from
    or args.vocabulary_parser_only or args.vocabulary_parser_profile
):
    parser.error("--synonym-width-only requires --vocabulary and cannot load, convert or retain a build.")
if args.vocabulary_parser_only and (
    not args.vocabulary or not args.vocabulary_parser_profile or args.sample or args.convert
    or args.retain_on_success or args.publish_from
):
    parser.error("--vocabulary-parser-only requires vocabulary and its profile, without build/publish flags.")
if args.vocabulary_parser_profile and not args.vocabulary:
    parser.error("--vocabulary-parser-profile requires --vocabulary.")
if args.publish_from and (args.sample or args.vocabulary or args.convert):
    parser.error("--publish-from cannot be combined with sample/vocabulary/conversion inputs.")
if args.publish_gold and not args.publish_from:
    parser.error("--publish-gold requires --publish-from.")
if args.convert and not (args.sample and args.vocabulary):
    parser.error("--convert requires both --sample and --vocabulary.")
if args.retain_on_success and not (args.vocabulary or args.publish_from):
    parser.error("--retain-on-success requires --vocabulary or --publish-from.")
TENANT = str(UUID(args.tenant))
WORKSPACE = str(UUID(args.workspace))
HERE = Path(__file__).parent
ROOT = HERE.parent
RESULT = args.report.resolve()
if RESULT.exists():
    parser.error("Evidence report already exists; choose a new path.")
publication_items = {}
publication_source_fingerprints = {}
if args.publish_from:
    prior = json.loads(args.publish_from.read_text(encoding="utf-8"))
    if not any(check["check"] == "omop_build_verified" and check.get("converted") is True
               for check in prior.get("checks", [])):
        parser.error("Delta publication requires a successful converted OMOP build.")
    if not any(check["check"] == "retained_build_verified" for check in prior.get("checks", [])):
        parser.error("Delta publication requires verified retained build resources.")
    publication_source_fingerprints = {
        check["table"]: {"sha256": check["sha256"], "bytes": check["bytes"]}
        for check in prior.get("checks", [])
        if check["check"] in {"synthea_uploaded", "synthetic_source_uploaded"}
    }
    if len(publication_source_fingerprints) != 18:
        parser.error("Delta publication requires all 18 source-load input fingerprints.")
    for kind in ("SQLDatabase", "Lakehouse"):
        candidates = [item for item in prior.get("created", []) if item["type"] == kind]
        if len(candidates) != 1:
            parser.error("Expected one retained SQL database and one retained lakehouse.")
        publication_items[kind] = candidates[0]
sample_tables = {}
sample_folder = None
if args.sample:
    sample = json.loads((args.sample / "sample-manifest.json").read_text(encoding="utf-8"))
    if sample.get("status") != "PASS" or sample.get("synthea_version") != "3.3.0":
        parser.error("A successful Synthea 3.3.0 sample manifest is required.")
    sample_folder = args.sample / "converter-csv"
    sample_tables = {name: details for name, details in sample["tables"].items()
                     if details.get("converter_table")}
    if len(sample_tables) != 18 or any(not re.fullmatch("[a-z_]+", name) for name in sample_tables):
        parser.error("Expected exactly 18 supported source table names.")
    if {path.name for path in sample_folder.iterdir()} != {name + ".csv" for name in sample_tables}:
        parser.error("Converter staging must contain exactly the 18 supported CSVs.")
    for name, details in sample_tables.items():
        with (sample_folder / (name + ".csv")).open("rb") as stream:
            checksum = hashlib.file_digest(stream, "sha256").hexdigest()
        if checksum != details["sha256"]:
            parser.error(f"Source fingerprint mismatch: {name}.")
vocabulary_tables = {}
if args.vocabulary:
    manifest = json.loads((args.vocabulary / "merge-manifest.json").read_text(encoding="utf-8"))
    if manifest.get("merge_status") != "PASS" or set(manifest.get("tables", {})) != set(COLUMNS):
        parser.error("A successful full nine-table vocabulary merge manifest is required.")
    csv_names = {path.name for path in args.vocabulary.iterdir() if path.suffix.lower() == ".csv"}
    if csv_names != {name.upper() + ".csv" for name in COLUMNS}:
        parser.error("Vocabulary staging must contain exactly the nine declared uppercase CSVs.")
    for name, details in manifest["tables"].items():
        path = args.vocabulary / (name.upper() + ".csv")
        if (type(details.get("output_rows")) is not int or details["output_rows"] <= 0
                or type(details.get("bytes")) is not int or path.stat().st_size != details["bytes"]):
            parser.error(f"Invalid vocabulary row/byte metadata: {name}.")
        with path.open("rb") as stream:
            checksum = hashlib.file_digest(stream, "sha256").hexdigest()
        if checksum != details["sha256"]:
            parser.error(f"Vocabulary fingerprint mismatch: {name}.")
        vocabulary_tables[name] = {
            "rows": details["output_rows"], "bytes": details["bytes"], "sha256": checksum,
        }
        if "r_parser_canonical_sha256" in details:
            canonical = details["r_parser_canonical_sha256"]
            if (name != "concept_synonym" or not isinstance(canonical, str)
                    or len(canonical) != 64 or any(c not in "0123456789abcdef" for c in canonical)):
                parser.error("Invalid vocabulary parser verification metadata.")
            vocabulary_tables[name]["r_parser_canonical_sha256"] = canonical
    if args.vocabulary_parser_profile:
        profile = json.loads(args.vocabulary_parser_profile.read_text(encoding="utf-8"))
        try:
            validate_profile(profile, vocabulary_tables)
        except InspectionError as error:
            parser.error(str(error))
        for name, entry in profile["tables"].items():
            if entry["reader"] == "fread" and needs_csv_reader(
                args.vocabulary / (name.upper() + ".csv"), name
            ):
                parser.error("Vocabulary parser profile selects an unsafe fast reader.")
            vocabulary_tables[name].update(
                {key: entry[key] for key in ("reader", "canonical_sha256", "boundary_indices")
                 if key in entry}
            )
    elif not args.synonym_width_only:
        parser.error("Vocabulary builds require --vocabulary-parser-profile.")
SQL_MODE = True
BULK_MODE = True
BASE = "https://api.fabric.microsoft.com/v1"
PREFIX = f"/workspaces/{WORKSPACE}"
TAG = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S") + "_" + uuid4().hex[:6]
created = []
intended = {}
job_url = None
job_terminal = False
successful = False
evidence = {"started_utc": datetime.now(timezone.utc).isoformat(), "checks": [], "created": created}


def record(check, **details):
    evidence["checks"].append({"check": check, **details})
    RESULT.parent.mkdir(parents=True, exist_ok=True)
    RESULT.write_text(json.dumps(evidence, indent=2), encoding="utf-8")
    print(json.dumps(evidence["checks"][-1]), flush=True)


def token(resource):
    run = subprocess.run(
        [shutil.which("pwsh"), "-NoProfile", "-File", str(ROOT / "tools" / "workshop-az.ps1"),
         "account", "get-access-token", "--tenant", TENANT,
         "--resource", resource, "--output", "json"],
        cwd=ROOT, capture_output=True, text=True, timeout=90,
    )
    if run.returncode:
        raise RuntimeError("Workspace-local token acquisition failed; output withheld.")
    return json.loads(run.stdout)["accessToken"]


fabric_token = token("https://api.fabric.microsoft.com")
claims = json.loads(base64.urlsafe_b64decode(fabric_token.split(".")[1] + "==="))
if claims.get("tid", "").lower() != TENANT:
    raise RuntimeError("Unexpected tenant; refusing all cloud operations.")
session = requests.Session()
session.headers["Authorization"] = "Bearer " + fabric_token
session.headers["x-ms-fabric-skill"] = "spark-cli"


def canonical(location):
    parsed = urlparse(location)
    if not parsed.path.startswith(("/v1" + PREFIX + "/", "/v1/operations/")):
        raise ValueError("Operation location outside allowed paths.")
    return BASE + parsed.path.removeprefix("/v1")


def call(method, path, body=None, expected=(200, 201, 202, 204)):
    global claims
    url = path if path.startswith("https://") else BASE + path
    parsed = urlparse(url)
    if (parsed.scheme != "https" or parsed.netloc != "api.fabric.microsoft.com"
            or not (parsed.path == "/v1" + PREFIX or
                    parsed.path.startswith(("/v1" + PREFIX + "/", "/v1/operations/")))):
        raise ValueError("Request outside authorized scope.")
    skill = "sqldb-cli" if "/sqlDatabases" in parsed.path else "spark-cli"
    if time.time() >= claims["exp"] - 300:
        refreshed = token("https://api.fabric.microsoft.com")
        claims = json.loads(base64.urlsafe_b64decode(refreshed.split(".")[1] + "==="))
        if claims.get("tid", "").lower() != TENANT:
            raise RuntimeError("Unexpected refreshed tenant; refusing cloud operations.")
        session.headers["Authorization"] = "Bearer " + refreshed
    response = session.request(
        method, url, json=body, headers={"x-ms-fabric-skill": skill},
        timeout=90, allow_redirects=False,
    )
    if response.status_code not in expected:
        data = response.json() if "json" in response.headers.get("Content-Type", "") else {}
        error = data.get("errorCode", (data.get("error") or {}).get("code", "Unspecified"))
        private = RESULT.with_name(RESULT.stem + ".api-error-" + uuid4().hex[:8] + ".private.json")
        private.parent.mkdir(parents=True, exist_ok=True)
        private.write_text(json.dumps({
            "http_status": response.status_code, "error": data,
            "retry_after": response.headers.get("Retry-After"),
            "request_id": response.headers.get("request-id", response.headers.get("x-ms-request-id")),
        }, indent=2), encoding="utf-8")
        record("api_error", method=method, path=parsed.path,
               http_status=response.status_code, error_code=error,
               retry_after=response.headers.get("Retry-After"),
               private_diagnostic=private.name)
        raise RuntimeError(f"Fabric API HTTP {response.status_code}: {error}")
    return response


def finish(response, seconds=600):
    if response.status_code != 202:
        return response.json() if response.content else {}
    location = canonical(response.headers["Location"])
    deadline = time.monotonic() + seconds
    delay = max(1, int(response.headers.get("Retry-After", "5")))
    while time.monotonic() + delay < deadline:
        time.sleep(delay)
        response = call("GET", location)
        state = response.json()
        if state.get("status") == "Succeeded":
            result = call("GET", location.rstrip("/") + "/result")
            return result.json() if result.content else {}
        if state.get("status") in {"Failed", "Cancelled"}:
            record("operation_failed", status=state["status"], error=state.get("error"))
            raise RuntimeError("Fabric item operation failed.")
        delay = max(1, int(response.headers.get("Retry-After", "5")))
    raise TimeoutError("Fabric item operation timed out.")


def items():
    found = []
    path = PREFIX + "/items"
    while path:
        page = call("GET", path).json()
        found.extend(page.get("value", []))
        path = canonical(page["continuationUri"]) if page.get("continuationUri") else None
        if page.get("continuationToken") and path is None:
            raise RuntimeError("Unexpected pagination without continuation URI.")
    return found


def create(kind, item_type, label, **extra):
    prefix = "HDAA_OMOPBuild" if args.retain_on_success else "HDAA_RProbe"
    name = f"{prefix}_{label}_{TAG}"
    intended[name] = item_type
    item = finish(call("POST", PREFIX + "/" + kind,
                       {"displayName": name,
                        "description": ("HDAA synthetic OMOP validation build; not a published workshop release."
                                        if args.retain_on_success else
                                        "Disposable technical OHDSI R compatibility probe."),
                        **extra}))
    created.append({"id": item["id"], "displayName": name, "type": item_type})
    record("created_item", **created[-1])
    return item


def cell(source):
    return {"cell_type": "code", "metadata": {}, "execution_count": None,
            "outputs": [], "source": (source.rstrip("\n") + "\n").splitlines(keepends=True)}


def upload_inputs(lakehouse_id, source_folder, tables, subfolder, uppercase=False):
    storage_headers = {
        "Authorization": "Bearer " + token("https://storage.azure.com/"),
        "x-ms-version": "2021-06-08",
    }
    token_started = time.monotonic()
    base = f"https://onelake.dfs.fabric.microsoft.com/{WORKSPACE}/{lakehouse_id}/Files/r-compat"
    for folder in ("", "/" + subfolder):
        response = requests.put(
            base + folder, params={"resource": "directory"},
            headers=storage_headers, timeout=90, allow_redirects=False,
        )
        if response.status_code == 409 and response.headers.get("x-ms-error-code") == "PathAlreadyExists":
            existing = requests.head(base + folder, headers=storage_headers, timeout=90,
                                     allow_redirects=False)
            existing.raise_for_status()
            if existing.headers.get("x-ms-resource-type") != "directory":
                raise RuntimeError("Input staging path exists but is not a directory.")
        else:
            response.raise_for_status()
    for name, details in sorted(tables.items()):
        filename = (name.upper() if uppercase else name) + ".csv"
        url = base + "/" + subfolder + "/" + filename
        response = requests.put(
            url, params={"resource": "file"}, headers=storage_headers,
            timeout=90, allow_redirects=False,
        )
        response.raise_for_status()
        checksum = hashlib.sha256()
        position = 0
        with (source_folder / filename).open("rb") as stream:
            while chunk := stream.read(16 * 1024 * 1024):
                if time.monotonic() - token_started >= 2700:
                    storage_headers["Authorization"] = "Bearer " + token("https://storage.azure.com/")
                    token_started = time.monotonic()
                response = requests.patch(
                    url, params={"action": "append", "position": position},
                    headers=storage_headers, data=chunk, timeout=120, allow_redirects=False,
                )
                response.raise_for_status()
                checksum.update(chunk)
                position += len(chunk)
        if checksum.hexdigest() != details["sha256"] or position != details["bytes"]:
            raise RuntimeError(f"Input file changed while uploading: {name}.")
        response = requests.patch(
            url, params={"action": "flush", "position": position}, headers=storage_headers,
            timeout=90, allow_redirects=False,
        )
        response.raise_for_status()
        record(subfolder + "_uploaded", table=name, rows=details["rows"],
               bytes=position, sha256=checksum.hexdigest())


try:
    target = call("GET", PREFIX).json()
    if target["id"].lower() != WORKSPACE:
        raise RuntimeError("Workspace verification failed.")
    if not target.get("capacityId"):
        raise RuntimeError("Workspace has no assigned capacity.")
    record("target_verified", existing_item_count=len(items()))
    jdbc_url = None
    if SQL_MODE:
        database = (publication_items["SQLDatabase"] if args.publish_from
                    else create("sqlDatabases", "SQLDatabase", "SQL"))
        if args.publish_from:
            current = call("GET", f"{PREFIX}/items/{database['id']}").json()
            if current["type"] != "SQLDatabase" or current["displayName"] != database["displayName"]:
                raise RuntimeError("Retained SQL database identity does not match the build.")
        properties = call("GET", f"{PREFIX}/sqlDatabases/{database['id']}").json()["properties"]
        server = properties["serverFqdn"].replace(",", ":")
        jdbc_url = (f"jdbc:sqlserver://{server};databaseName={properties['databaseName']};"
                    "encrypt=true;trustServerCertificate=false;loginTimeout=30")
        record("sql_database_resolved" if args.publish_from else "sql_database_created",
               id=database["id"])
    lakehouse = (publication_items["Lakehouse"] if args.publish_from
                 else create("lakehouses", "Lakehouse", "LH", creationPayload={"enableSchemas": True}))
    lh = call("GET", f"{PREFIX}/lakehouses/{lakehouse['id']}").json()
    if args.publish_from and lh["displayName"] != lakehouse["displayName"]:
        raise RuntimeError("Retained lakehouse identity does not match the build.")
    if lh.get("properties", {}).get("defaultSchema") != "dbo":
        raise RuntimeError("Probe lakehouse lacks schemas.")
    if sample_tables:
        upload_inputs(lakehouse["id"], sample_folder, sample_tables, "synthea")
    if vocabulary_tables:
        uploaded_tables = ({"concept_synonym": vocabulary_tables["concept_synonym"]}
                           if args.synonym_width_only else vocabulary_tables)
        if args.vocabulary_parser_only:
            uploaded_tables = {name: entry for name, entry in vocabulary_tables.items()
                               if entry["reader"] == "readr"}
        upload_inputs(lakehouse["id"], args.vocabulary, uploaded_tables, "vocabulary", uppercase=True)
    omop_source = (HERE / "fabric_omop_conversion.R").read_text(encoding="utf-8") if vocabulary_tables else ""
    r_source = (HERE / "fabric_r_probe.R").read_text(encoding="utf-8")
    sql_path = HERE / "fabric_sql_loading_probe.R"
    sql_source = (sql_path.read_text(encoding="utf-8")
                  .replace("__JDBC_URL__", jdbc_url)
                  .replace("__TENANT_ID__", TENANT)) if SQL_MODE else ""
    callback_source = (HERE / "HdaaProbeTokenCallback.java").read_text(encoding="utf-8")
    bulk_source = (HERE / "HdaaBulkCopyEvidence.java").read_text(encoding="utf-8")
    setup = f"""from pathlib import Path
import json
import os
import re
import shutil
import subprocess
import time

probe = Path("/lakehouse/default/Files/r-compat")
probe.mkdir(parents=True, exist_ok=True)
(probe / "probe.R").write_text({r_source!r}, encoding="utf-8")
(probe / "sql-probe.R").write_text({sql_source!r}, encoding="utf-8")
(probe / "omop-conversion.R").write_text({omop_source!r}, encoding="utf-8")
(probe / "HdaaProbeTokenCallback.java").write_text({callback_source!r}, encoding="utf-8")
(probe / "HdaaBulkCopyEvidence.java").write_text({bulk_source!r}, encoding="utf-8")
(probe / "source-expected.json").write_text({json.dumps({name: details["rows"] for name, details in sample_tables.items()})!r}, encoding="utf-8")
(probe / "vocabulary-expected.json").write_text({json.dumps(vocabulary_tables)!r}, encoding="utf-8")
(probe / "python-runtime.json").write_text(json.dumps({{"spark_version": spark.version, "r_executable": shutil.which("R"), "rscript_executable": shutil.which("Rscript")}}))
environment = dict(os.environ)
environment["HDAA_R_LIB"] = "/tmp/hdaa-r-{lakehouse['id']}"
environment["HDAA_TEST_SQL"] = {"'1'" if SQL_MODE else "'0'"}
java_home = Path(shutil.which("java")).resolve().parents[1]
environment["JAVA_HOME"] = str(java_home)
environment["LD_LIBRARY_PATH"] = str(java_home / "lib" / "server") + os.pathsep + environment.get("LD_LIBRARY_PATH", "")
(probe / "java-runtime.json").write_text(json.dumps({{
    "java_home": str(java_home), "session_ld_library_path_adjusted": True,
    "libjvm_exists": (java_home / "lib" / "server" / "libjvm.so").exists()
}}))
start = time.monotonic()
install = subprocess.run([shutil.which("Rscript"), "--vanilla", str(probe / "probe.R")],
                         env=environment, text=True, capture_output=True, timeout=1200)
log = install.stdout + "\\n" + install.stderr
(probe / "install-log.txt").write_text(log)
error_lines = [line for line in log.splitlines() if re.search(r"error|not available|non-zero|failed|cannot|not found|unable|JAVA_HOME", line, re.I)]
(probe / "install-diagnostics.json").write_text(json.dumps({{
    "exit_code": install.returncode, "elapsed_seconds": round(time.monotonic() - start),
    "error_lines": error_lines[-40:], "log_tail": log[-7000:] if install.returncode else ""
}}))
if {SQL_MODE!r} and install.returncode == 0:
    callback_dir = Path(environment["HDAA_R_LIB"]) / "callback"
    callback_dir.mkdir(exist_ok=True)
    driver = Path(environment["HDAA_R_LIB"]) / "jdbc" / "mssql-jdbc-13.2.0.jre11.jar"
    compile_result = subprocess.run(
        [shutil.which("javac"), "--release", "11", "-classpath", str(driver),
         "-d", str(callback_dir), str(probe / "HdaaProbeTokenCallback.java")]
         + ([str(probe / "HdaaBulkCopyEvidence.java")] if {BULK_MODE!r} else []),
        capture_output=True, text=True, timeout=90)
    (probe / "callback-compile.json").write_text(json.dumps({{
        "exit_code": compile_result.returncode, "diagnostic": compile_result.stderr[-3000:]
    }}))
    if compile_result.returncode:
        raise RuntimeError("JDBC token callback compilation failed; see technical diagnostics.")
"""
    doc = {
        "nbformat": 4, "nbformat_minor": 5,
        "metadata": {
            "kernelspec": {"display_name": "Synapse PySpark", "language": "python", "name": "synapse_pyspark"},
            "language_info": {"name": "python"},
            "dependencies": {"lakehouse": {
                "default_lakehouse": lakehouse["id"],
                "default_lakehouse_name": lakehouse["displayName"],
                "default_lakehouse_workspace_id": WORKSPACE,
                "known_lakehouses": [{"id": lakehouse["id"]}],
            }},
        },
        "cells": [
            {"cell_type": "markdown", "metadata": {}, "source": [
                "# HDAA loading and OMOP validation\n",
                "Install the proven pinned runtime in session scope. Compare ordinary JDBC batches ",
                "with the driver bulk-copy option without changing upstream OHDSI insertion code.\n"
            ]},
            cell(setup),
            {"cell_type": "markdown", "metadata": {}, "source": [
                "## Validate the actual SparkR kernel\n",
                "A separate installer passing does not establish that the active kernel can load ",
                "the packages or acquire a runtime SQL token.\n"
            ]},
            cell(
            '%%sparkr\n'
            + ('options(java.parameters = c("-Xmx4g", "-Dfile.encoding=UTF-8"))\n'
               if vocabulary_tables else '')
            +
            f'.libPaths(c("/tmp/hdaa-r-{lakehouse["id"]}", .libPaths()))\n'
            f'Sys.setenv(DATABASECONNECTOR_JAR_FOLDER = "/tmp/hdaa-r-{lakehouse["id"]}/jdbc")\n'
            'java <- jsonlite::fromJSON("/lakehouse/default/Files/r-compat/java-runtime.json")\n'
            'dyn.load(file.path(java$java_home, "lib/server/libjvm.so"), local = FALSE)\n'
            'packages <- c("SqlRender", "DatabaseConnector", "CommonDataModel", "ETLSyntheaBuilder")\n'
            'errors <- list()\n'
            'loaded <- setNames(lapply(packages, function(name) {\n'
            '  tryCatch({loadNamespace(name); TRUE}, error = function(e) {\n'
            '    errors[[name]] <<- conditionMessage(e); FALSE\n'
            '  })\n'
            '}), packages)\n'
            'sql_token_available <- tryCatch({\n'
            '  sql_token <- notebookutils.credentials.getToken("https://database.windows.net/")\n'
            '  valid <- is.character(sql_token) && nchar(sql_token) > 100\n'
            '  rm(sql_token); valid\n'
            '}, error = function(e) {errors[["sql_token"]] <<- conditionMessage(e); FALSE})\n'
            'jsonlite::write_json(list(r_version = R.version.string, loaded = loaded, '
            'sql_token_available = sql_token_available, errors = errors), '
            '"/lakehouse/default/Files/r-compat/kernel.json", auto_unbox = TRUE)\n'
        )],
    }
    if SQL_MODE:
        doc["cells"].append({"cell_type": "markdown", "metadata": {}, "source": [
            "## Execute and verify the technical SQL proof\n",
            "Verify generated technical values and require completed bulk-copy evidence without fallback. ",
            "If supplied, load the synthetic source sample using explicit ordinary batches and reconcile ",
            "all 18 table counts. This does not execute OMOP clinical conversion.\n"
        ]})
        doc["cells"].append(cell('%%sparkr\nsource("/lakehouse/default/Files/r-compat/sql-probe.R")\n'))
    if vocabulary_tables:
        doc["cells"].append({"cell_type": "markdown", "metadata": {}, "source": [
            "## Load full vocabulary and validate the OMOP build\n",
            "Retain all nine vocabulary tables. Validate the table-specific CSV reader contract, ",
            "measure actual R/JVM process high-water memory, and require completed bulk-copy calls ",
            "without fallback. Clinical conversion runs only after full count reconciliation.\n",
            "The adapter preserves upstream date, type and drug-strength NULL rules; ",
            "terminology must never be silently pruned to make the run fit.\n"
        ]})
        doc["cells"].append(cell(
            '%%sparkr\n'
            'source("/lakehouse/default/Files/r-compat/omop-conversion.R")\n'
            'connection_factory <- function(bulk = FALSE) {\n'
            '  refresh_sql_token()\n'
            '  DatabaseConnector::createConnectionDetails(\n'
            '    dbms = "sql server",\n'
            '    connectionString = paste0(' + json.dumps(jdbc_url) + ',\n'
            '      ";accessTokenCallbackClass=HdaaProbeTokenCallback",\n'
            '      ";useBulkCopyForBatchInsert=", tolower(as.character(bulk))),\n'
            '    pathToDriver = Sys.getenv("DATABASECONNECTOR_JAR_FOLDER"))\n'
            '}\n'
            'tryCatch(run_omop_conversion(\n'
            '  connection_factory = connection_factory,\n'
            '  vocabulary_dir = "/lakehouse/default/Files/r-compat/vocabulary",\n'
            '  vocabulary_manifest = "/lakehouse/default/Files/r-compat/vocabulary-expected.json",\n'
            '  convert = ' + ("TRUE" if args.convert else "FALSE") + ',\n'
            '  synonym_width_only = ' + ("TRUE" if args.synonym_width_only else "FALSE") + ',\n'
            '  parser_only = ' + ("TRUE" if args.vocabulary_parser_only else "FALSE") + '),\n'
            '  finally = {\n'
            '    rJava::.jcall("HdaaProbeTokenCallback", "V", "clear")\n'
            '    sql_token <- NULL\n'
            '  })\n'
        ))
    if args.publish_from:
        publisher = (HERE / "fabric_omop_publish.py").read_text(encoding="utf-8")
        doc["cells"] = [
            {"cell_type": "markdown", "metadata": {}, "source": [
                "# Publish the validated synthetic OMOP build\n",
                "Read the reconciled SQL build and retain the full vocabulary. Publish to an ",
                "input-fingerprinted Delta schema so an incomplete build cannot replace a prior release.\n"
            ]},
            cell(publisher),
            {"cell_type": "markdown", "metadata": {}, "source": [
                "## Reconcile and activate the data foundation\n",
                "Check every table count and type after publication. Reuse only manifest-verified ",
                "tables on reruns; reject unexplained existing data rather than overwriting it. ",
                "Core clinical checks are not a substitute for the broader clinical review.\n"
            ]},
            cell("import notebookutils\n"
                 "publish_omop(spark, " + json.dumps(jdbc_url) +
                 ", notebookutils.credentials.getToken,\n"
                 "  expected_source_fingerprints=" + repr(publication_source_fingerprints) + ")\n"),
        ]
        if args.publish_gold:
            gold_source = (HERE / "hdaa_gold.py").read_text(encoding="utf-8")
            doc["cells"].extend([
                {"cell_type": "markdown", "metadata": {}, "source": [
                    "## Curate and reconcile provisional workshop Gold\n",
                    "Use manifest-backed OMOP tables and explicit as-of/denominator definitions. ",
                    "Clinical and business policy approval remains a separate release gate.\n"
                ]},
                cell(gold_source),
                cell("from pathlib import Path\nimport json\n"
                     "probe = Path('/lakehouse/default/Files/r-compat')\n"
                     "published = json.loads((probe / 'publication.json').read_text(encoding='utf-8'))\n"
                     "if published.get('status') != 'PASS':\n"
                     "    raise RuntimeError('Gold requires verified Delta publication.')\n"
                     "gold = publish_gold(spark, published['schema'], as_of='2026-10-01')\n"
                     "(probe / 'gold.json').write_text(json.dumps(gold, indent=2), encoding='utf-8')\n"
                     "if gold.get('status') != 'PASS':\n"
                     "    raise RuntimeError('Gold reconciliation failed.')\n"),
            ])
    else:
        verified_files = ["packages.json", "sql.json"] + (["omop.json"] if vocabulary_tables else [])
        doc["cells"].append({"cell_type": "markdown", "metadata": {}, "source": [
            "## Enforce the pipeline outcome\n",
            "SparkR can report an error without failing the enclosing notebook job. ",
            "Check the persisted stage assertions from Python so a pipeline cannot treat ",
            "an incomplete load or conversion as a successful build.\n"
        ]})
        doc["cells"].append(cell(
            "from pathlib import Path\nimport json\n"
            "probe = Path('/lakehouse/default/Files/r-compat')\n"
            f"for name in {verified_files!r}:\n"
            "    result = json.loads((probe / name).read_text(encoding='utf-8'))\n"
            "    if result.get('status') != 'PASS':\n"
            "        raise RuntimeError('Loading assertions failed in ' + name + '; inspect aggregate evidence.')\n"
            "kernel = json.loads((probe / 'kernel.json').read_text(encoding='utf-8'))\n"
            "if (len(kernel.get('loaded', {})) != 4 or not all(kernel['loaded'].values())\n"
            "        or kernel.get('sql_token_available') is not True):\n"
            "    raise RuntimeError('Runtime kernel assertions did not pass.')\n"
        ))
    part = {"path": "notebook-content.ipynb",
            "payload": base64.b64encode(json.dumps(doc).encode()).decode(),
            "payloadType": "InlineBase64"}
    notebook = create("notebooks", "Notebook", "NB",
                      definition={"format": "ipynb", "parts": [part]})
    recent = call("GET", f"{PREFIX}/items/{notebook['id']}/jobs/instances").json()
    if recent.get("value"):
        raise RuntimeError("Unexpected existing job on a newly created probe notebook.")
    run = call("POST", f"{PREFIX}/items/{notebook['id']}/jobs/instances?jobType=RunNotebook")
    job_url = canonical(run.headers["Location"])
    record("notebook_job_started", job_url=job_url)
    job_bound = 5400 if vocabulary_tables or args.publish_from else 1500
    deadline = time.monotonic() + job_bound
    delay = max(5, int(run.headers.get("Retry-After", "30")))
    previous = None
    job = {}
    while time.monotonic() + delay < deadline:
        time.sleep(delay)
        response = call("GET", job_url)
        job = response.json()
        state = job.get("status")
        if state != previous:
            record("notebook_job", status=state, job_id=job.get("id"))
            previous = state
        if state in {"Completed", "Failed", "Cancelled", "Deduped"}:
            job_terminal = True
            break
        delay = max(10, int(response.headers.get("Retry-After", "20")))
    storage_token = token("https://storage.azure.com/")
    filenames = ["python-runtime.json", "java-runtime.json", "packages.json",
                 "install-diagnostics.json", "kernel.json"]
    if SQL_MODE:
        filenames.extend(("callback-compile.json", "sql.json"))
    if vocabulary_tables:
        filenames.append("omop.json")
    if args.publish_from:
        filenames = ["publication.json"]
        if args.publish_gold:
            filenames.append("gold.json")
    for filename in filenames:
        url = (f"https://onelake.dfs.fabric.microsoft.com/{WORKSPACE}/{lakehouse['id']}"
               f"/Files/r-compat/{filename}")
        response = requests.get(url, headers={"Authorization": "Bearer " + storage_token},
                                timeout=90, allow_redirects=False)
        if response.status_code == 404:
            record("probe_result_missing", file=filename)
        else:
            response.raise_for_status()
            result = response.json()
            if filename == "publication.json":
                result["tables"] = {
                    table: {key: value for key, value in details.items() if key != "schema"}
                    for table, details in result.get("tables", {}).items()
                }
            record("probe_result", file=filename, result=result)
    if vocabulary_tables and any(
        x["check"] == "probe_result" and x["file"] == "omop.json"
        and x["result"].get("status") == "FAIL" for x in evidence["checks"]
    ):
        private = requests.get(
            f"https://onelake.dfs.fabric.microsoft.com/{WORKSPACE}/{lakehouse['id']}"
            "/Files/r-compat/omop-private-diagnostic.json",
            headers={"Authorization": "Bearer " + storage_token}, timeout=90, allow_redirects=False,
        )
        private.raise_for_status()
        private_path = RESULT.with_suffix(".private.json")
        with private_path.open("x", encoding="utf-8") as stream:
            json.dump(private.json(), stream, indent=2)
        record("private_diagnostic_saved_locally", filename=private_path.name,
               contents_withheld=True)
    if not job_terminal:
        raise TimeoutError(f"R notebook exceeded its {job_bound // 60}-minute bound.")
    if job.get("status") != "Completed":
        record("notebook_failure", detail=job.get("failureReason"))
        raise RuntimeError("Fabric R notebook failed.")
    if not args.publish_from:
        package_result = next(
            x["result"] for x in evidence["checks"]
            if x["check"] == "probe_result" and x["file"] == "packages.json"
        )
        if package_result.get("status") != "PASS":
            raise RuntimeError("R package compatibility assertions did not pass.")
        kernel_result = next(
            x["result"] for x in evidence["checks"]
            if x["check"] == "probe_result" and x["file"] == "kernel.json"
        )
        if not all(kernel_result.get("loaded", {}).values()) or len(kernel_result.get("loaded", {})) != 4:
            raise RuntimeError("Actual SparkR kernel could not load all four OHDSI packages.")
        record("r_package_compatibility", status="PASS",
               limitation="Package loading alone does not establish database connectivity or clinical conversion.")
    if SQL_MODE and not args.publish_from:
        sql_result = next(
            x["result"] for x in evidence["checks"]
            if x["check"] == "probe_result" and x["file"] == "sql.json"
        )
        if sql_result.get("status") != "PASS":
            raise RuntimeError("Actual Fabric SQL compatibility assertions did not pass.")
        record("sql_loading_fidelity", status="PASS",
               limitation="This check covers loading fidelity; vocabulary, clinical and Delta gates are separate.")
    if vocabulary_tables:
        omop_result = next(
            x["result"] for x in evidence["checks"]
            if x["check"] == "probe_result" and x["file"] == "omop.json"
        )
        if omop_result.get("status") != "PASS":
            raise RuntimeError("Full vocabulary/OMOP assertions did not pass.")
        record(("vocabulary_width_diagnostic" if args.synonym_width_only
                else "vocabulary_parser_diagnostic" if args.vocabulary_parser_only
                else "omop_build_verified"),
               status="PASS", converted=args.convert,
               limitation="Delta publication and broader clinical review remain separate gates.")
    if args.publish_from:
        publication = next(
            x["result"] for x in evidence["checks"]
            if x["check"] == "probe_result" and x["file"] == "publication.json"
        )
        if publication.get("status") != "PASS":
            raise RuntimeError("Delta publication assertions did not pass.")
        record("delta_publication_verified", status="PASS", schema=publication["schema"],
               source_build_report=args.publish_from.name, published_workshop_release=False)
        if args.publish_gold:
            gold = next(
                x["result"] for x in evidence["checks"]
                if x["check"] == "probe_result" and x["file"] == "gold.json"
            )
            if gold.get("status") != "PASS":
                raise RuntimeError("Gold reconciliation assertions did not pass.")
            record("gold_publication_verified", status="PASS",
                   clinical_definitions="PROVISIONAL_REVIEW_REQUIRED")
    successful = True
finally:
    cleanup_safe = True
    if job_url and not job_terminal:
        try:
            state = call("GET", job_url).json().get("status")
            if state not in {"Completed", "Failed", "Cancelled", "Deduped"}:
                call("POST", job_url.rstrip("/") + "/cancel")
                deadline = time.monotonic() + 180
                while time.monotonic() < deadline:
                    state = call("GET", job_url).json().get("status")
                    if state in {"Completed", "Failed", "Cancelled", "Deduped"}:
                        break
                    time.sleep(10)
                else:
                    cleanup_safe = False
            record("job_cleanup", terminal_status=state, safe_to_delete=cleanup_safe)
        except (requests.RequestException, RuntimeError, ValueError, TimeoutError) as error:
            cleanup_safe = False
            record("job_cleanup", safe_to_delete=False, detail=str(error))
    if cleanup_safe and successful and args.retain_on_success:
        retained = {item["id"]: item for item in items() if item["displayName"] in intended}
        if any(retained.get(item["id"]) is None or
               retained[item["id"]]["displayName"] != item["displayName"] or
               retained[item["id"]]["type"] != item["type"] for item in created):
            raise RuntimeError("Successful build retention verification failed.")
        record("retained_build_verified", items=created,
               published_workshop_release=False)
    elif cleanup_safe:
        for item in items():
            if (intended.get(item["displayName"]) == item["type"]
                    and not any(x["id"] == item["id"] for x in created)):
                created.append({key: item[key] for key in ("id", "displayName", "type")})
        failures = []
        for item in reversed(created):
            try:
                current = call("GET", f"{PREFIX}/items/{item['id']}", expected=(200, 404))
                if current.status_code == 404:
                    record("cleanup", id=item["id"], status="ALREADY_ABSENT")
                    continue
                if current.json().get("displayName") != item["displayName"]:
                    raise RuntimeError("Cleanup identity mismatch.")
                finish(call("DELETE", f"{PREFIX}/items/{item['id']}"))
                record("cleanup", id=item["id"], status="DELETED")
            except (requests.RequestException, RuntimeError, ValueError, TimeoutError) as error:
                failures.append(item["id"])
                record("cleanup", id=item["id"], status="FAILED", detail=str(error))
        remaining = [item for item in items() if item["displayName"] in intended]
        record("cleanup_verified", remaining_probe_item_count=len(remaining),
               failed_ids=failures)
        if failures or remaining:
            raise RuntimeError("Probe cleanup incomplete; inspect recorded item IDs.")
    else:
        record("cleanup_deferred", items=created, reason="Notebook termination not confirmed.")
        raise RuntimeError("Probe items retained because notebook termination was not confirmed.")
