"""Build the self-contained execution notebook used by the Git-native bootstrap."""

import json


def code(text):
    return {"cell_type": "code", "metadata": {}, "execution_count": None,
            "outputs": [], "source": (text.rstrip() + "\n").splitlines(keepends=True)}


def markdown(text):
    return {"cell_type": "markdown", "metadata": {},
            "source": (text.rstrip() + "\n").splitlines(keepends=True)}


def worker_document(config, sources, workspace, lakehouse, jdbc, identity):
    runtime = {**config, "workspace": workspace, "lakehouse": lakehouse["id"],
               "lakehouse_name": lakehouse["displayName"],
               "jdbc": jdbc, "identity": identity}
    setup = f'''import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path
import notebookutils

config = {runtime!r}
sources = {sources!r}
probe = Path("/lakehouse/default/Files/r-compat")
probe.mkdir(parents=True, exist_ok=True)
code_dir = Path("/tmp/hdaa-code-" + config["identity"][:12])
code_dir.mkdir(parents=True, exist_ok=True)
for name, content in sources.items():
    (code_dir / name).write_text(content, encoding="utf-8")
sys.path.insert(0, str(code_dir))
state_path = probe / "worker-state.json"
if state_path.exists():
    prior = json.loads(state_path.read_text(encoding="utf-8"))
    if prior.get("identity") != config["identity"]:
        raise RuntimeError("A different build owns this lakehouse; refusing to overwrite.")
    if prior.get("status") not in {{"FOUNDATION_READY", "PASS"}}:
        raise RuntimeError("Incomplete build retained for diagnosis. Select a new release; no automatic reset.")
    reuse_complete = True
else:
    reuse_complete = False
    state_path.write_text(json.dumps({{"status": "RUNNING", "identity": config["identity"]}}))
(probe / "runtime-config.json").write_text(json.dumps({{**config, "reuse_complete": reuse_complete}}))
'''
    inputs = '''if not reuse_complete:
    import argparse
    import hashlib
    import requests
    from generate_synthea_sample import generate
    from prepare_vocabulary_for_r import prepare, validate_profile
    from validate_vocabulary import COLUMNS

    def download(url, destination, expected_sha):
        with requests.get(url, stream=True, timeout=120) as response:
            response.raise_for_status()
            with destination.open("wb") as stream:
                for chunk in response.iter_content(4 * 1024 * 1024):
                    stream.write(chunk)
        with destination.open("rb") as stream:
            actual = hashlib.file_digest(stream, "sha256").hexdigest()
        if actual != expected_sha:
            raise RuntimeError("Pinned public dependency checksum mismatch.")

    jar = code_dir / "synthea-with-dependencies.jar"
    download("https://github.com/synthetichealth/synthea/releases/download/v3.3.0/synthea-with-dependencies.jar",
             jar, "8ba04f7d73abadd5a377e41edf24c5c83935a1cb07c6d982cd5db731ef1cf445")
    converter = code_dir / "converter"
    ddl = converter / "inst/sql/sql_server/synthea_version/v330/create_synthea_tables.sql"
    ddl.parent.mkdir(parents=True, exist_ok=True)
    download("https://raw.githubusercontent.com/OHDSI/ETL-Synthea/9ee6eb1b933c70af7b80711332aa92327af1f7c5/inst/sql/sql_server/synthea_version/v330/create_synthea_tables.sql",
             ddl, "8b4ccddbad9761f869ac485761be4e8c46655553c09a27a83cad9648f7ffdde1")
    generated = code_dir / "generated"
    if generate(argparse.Namespace(jar=jar, converter_source=converter,
                                  output=generated, population=config["population"])) != 0:
        raise RuntimeError("Synthetic generation did not pass its source checks.")
    sample = json.loads((generated / "sample-manifest.json").read_text(encoding="utf-8"))
    (probe / "synthea").mkdir(exist_ok=True)
    expected_source = {}
    for name, details in sample["tables"].items():
        if details["converter_table"]:
            shutil.copyfile(generated / "converter-csv" / (name + ".csv"),
                            probe / "synthea" / (name + ".csv"))
            expected_source[name] = details["rows"]
    if len(expected_source) != 18:
        raise RuntimeError("Synthetic source staging must include all 18 converter tables.")
    (probe / "source-expected.json").write_text(json.dumps(expected_source))
    (probe / "sample-manifest.json").write_text(json.dumps(sample, indent=2))
    vocabulary = probe / "vocabulary"
    vocabulary.mkdir(exist_ok=True)
    base = config["vocabulary_uri"].rstrip("/")
    for name in ["merge-manifest.json"] + [table.upper() + ".csv" for table in COLUMNS]:
        if not notebookutils.fs.cp(base + "/" + name, "file:" + str(vocabulary / name)):
            raise RuntimeError("Authorized vocabulary staging failed; check source access.")
    profile_path = probe / "vocabulary-parser-profile.json"
    if hashlib.sha256((vocabulary / "merge-manifest.json").read_bytes()).hexdigest() != config["vocabulary_manifest_sha256"]:
        raise RuntimeError("Vocabulary manifest changed during bootstrap; no conversion will run.")
    prepare(vocabulary, profile_path)
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    manifest = json.loads((vocabulary / "merge-manifest.json").read_text(encoding="utf-8"))
    tables = {name: {"rows": entry["output_rows"], "bytes": entry["bytes"],
                     "sha256": entry["sha256"]} for name, entry in manifest["tables"].items()}
    validate_profile(profile, tables)
    for name, entry in profile["tables"].items():
        tables[name].update({key: entry[key] for key in
                            ("reader", "canonical_sha256", "boundary_indices") if key in entry})
    (probe / "vocabulary-expected.json").write_text(json.dumps(tables))
    # The upstream loader accepts only the nine data files in its input directory.
    (vocabulary / "merge-manifest.json").unlink()
'''
    install = '''if not reuse_complete:
    environment = dict(os.environ)
    environment["HDAA_R_LIB"] = "/tmp/hdaa-r-" + config["lakehouse"]
    java_home = Path(shutil.which("java")).resolve().parents[1]
    environment["JAVA_HOME"] = str(java_home)
    environment["LD_LIBRARY_PATH"] = str(java_home / "lib/server") + os.pathsep + environment.get("LD_LIBRARY_PATH", "")
    (probe / "java-runtime.json").write_text(json.dumps({"java_home": str(java_home)}))
    install = subprocess.run([shutil.which("Rscript"), "--vanilla", str(code_dir / "fabric_r_probe.R")],
                             env=environment, capture_output=True, timeout=1800)
    (probe / "install-private.log").write_bytes(install.stdout + b"\\n" + install.stderr)
    if install.returncode:
        raise RuntimeError("Pinned R package installation failed; inspect private install log.")
    library = Path(environment["HDAA_R_LIB"])
    callback = library / "callback"
    callback.mkdir(exist_ok=True)
    compile_result = subprocess.run([
        shutil.which("javac"), "--release", "11", "-classpath",
        str(library / "jdbc/mssql-jdbc-13.2.0.jre11.jar"), "-d", str(callback),
        str(code_dir / "HdaaProbeTokenCallback.java"), str(code_dir / "HdaaBulkCopyEvidence.java")
    ], capture_output=True, timeout=90)
    (probe / "compile-private.log").write_bytes(compile_result.stderr)
    if compile_result.returncode:
        raise RuntimeError("SQL callback compilation failed.")
    import base64
    fabric_token = notebookutils.credentials.getToken("pbi")
    tenant = json.loads(base64.urlsafe_b64decode(fabric_token.split(".")[1] + "==="))["tid"]
    del fabric_token
    sql_script = sources["fabric_sql_loading_probe.R"].replace("__JDBC_URL__", config["jdbc"]).replace("__TENANT_ID__", tenant)
    (probe / "sql-probe.R").write_text(sql_script, encoding="utf-8")
    (probe / "omop-conversion.R").write_text(sources["fabric_omop_conversion.R"], encoding="utf-8")
'''
    r = '''%%sparkr
options(java.parameters = c("-Xmx4g", "-Dfile.encoding=UTF-8"))
config <- jsonlite::fromJSON("/lakehouse/default/Files/r-compat/runtime-config.json")
if (!isTRUE(config$reuse_complete)) {
  .libPaths(c(paste0("/tmp/hdaa-r-", config$lakehouse), .libPaths()))
  Sys.setenv(DATABASECONNECTOR_JAR_FOLDER = paste0("/tmp/hdaa-r-", config$lakehouse, "/jdbc"))
  java <- jsonlite::fromJSON("/lakehouse/default/Files/r-compat/java-runtime.json")
  dyn.load(file.path(java$java_home, "lib/server/libjvm.so"), local = FALSE)
  stopifnot(all(vapply(c("SqlRender", "DatabaseConnector", "CommonDataModel", "ETLSyntheaBuilder"),
                        requireNamespace, logical(1), quietly = TRUE)))
  source("/lakehouse/default/Files/r-compat/sql-probe.R")
  source_result <- jsonlite::fromJSON("/lakehouse/default/Files/r-compat/sql.json")
  stopifnot(source_result$status == "PASS")
  source("/lakehouse/default/Files/r-compat/omop-conversion.R")
  connection_factory <- function(bulk = FALSE) {
    refresh_sql_token()
    DatabaseConnector::createConnectionDetails(
      dbms = "sql server", connectionString = paste0(config$jdbc,
        ";accessTokenCallbackClass=HdaaProbeTokenCallback;useBulkCopyForBatchInsert=",
        tolower(as.character(bulk))), pathToDriver = Sys.getenv("DATABASECONNECTOR_JAR_FOLDER"))
  }
  tryCatch(run_omop_conversion(
    connection_factory, "/lakehouse/default/Files/r-compat/vocabulary",
    "/lakehouse/default/Files/r-compat/vocabulary-expected.json", convert = TRUE
  ), finally = rJava::.jcall("HdaaProbeTokenCallback", "V", "clear"))
}
'''
    publish = '''from fabric_omop_publish import publish_omop
for filename in ("packages.json", "sql.json", "omop.json"):
    result = json.loads((probe / filename).read_text(encoding="utf-8"))
    if result.get("status") != "PASS":
        raise RuntimeError("Build assertions failed in " + filename + "; see aggregate stage.")
publication = publish_omop(spark, config["jdbc"], notebookutils.credentials.getToken)
'''
    # publish_omop persists the schema to publication.json rather than returning its report.
    gold = '''publication = json.loads((probe / "publication.json").read_text(encoding="utf-8"))
if publication.get("status") != "PASS":
    raise RuntimeError("OMOP Delta publication is not ready.")
from hdaa_gold import publish_gold
gold_result = publish_gold(spark, publication["schema"], as_of=config["as_of"])
(probe / "gold.json").write_text(json.dumps(gold_result, indent=2))
if gold_result.get("status") != "PASS":
    raise RuntimeError("Gold reconciliation failed.")
state_path.write_text(json.dumps({"status": "FOUNDATION_READY", "identity": config["identity"],
                                 "omop_schema": publication["schema"], "gold": gold_result}, indent=2))
'''
    references = '''from fabric_reference import publish_references
reference_result = publish_references(
    spark, gold_result, config["workspace"], config["lakehouse"],
    notebookutils.credentials.getToken, sources["agent-instructions.md"],
    lab_sources={name.removesuffix(".native.py"): text for name, text in sources.items()
                 if name.endswith(".native.py")},
    lab_binding={
        "workspace_id": config["workspace"], "lakehouse_id": config["lakehouse"],
        "lakehouse_name": config["lakehouse_name"], "omop_schema": publication["schema"],
        "gold_schema": gold_result["schema"], "as_of": config["as_of"],
    },
)
state_path.write_text(json.dumps({
    "status": "PASS", "identity": config["identity"], "omop_schema": publication["schema"],
    "gold": gold_result, "references": reference_result,
}, indent=2))
print(json.dumps({"status": "PASS", "population": config["population"],
                  "omop_schema": publication["schema"],
                  "reference_artifacts": reference_result["status"],
                  "clinical_review": "PROVISIONAL_KPI_DEFINITIONS_REQUIRE_DOMAIN_APPROVAL"}))
'''
    return {
        "nbformat": 4, "nbformat_minor": 5,
        "metadata": {
            "kernelspec": {"display_name": "Synapse PySpark", "language": "python", "name": "synapse_pyspark"},
            "language_info": {"name": "python"},
            "dependencies": {"lakehouse": {
                "default_lakehouse": lakehouse["id"], "default_lakehouse_name": lakehouse["displayName"],
                "default_lakehouse_workspace_id": workspace, "known_lakehouses": [{"id": lakehouse["id"]}],
            }},
        },
        "cells": [
            markdown("# HDAA data foundation\nKeep licensed terminology in authorized OneLake storage. Never redistribute vocabulary through Git or participant packages."),
            code(setup),
            markdown("## Reproducible inputs\nGenerate Synthea 3.3.0 in Fabric with pinned seeds, schema and JAR checksum. Profile complete licensed vocabulary values; no terminology pruning or width expansion."),
            code(inputs),
            markdown("## Session-scoped runtime\nPinned OHDSI packages and the verified JDBC driver avoid changing a shared environment. SQL authentication uses short-lived runtime tokens."),
            code(install),
            markdown("## Load, reconcile and convert\nUse ordinary source batches and measured vocabulary bulk batches. Clinical conversion runs only after every full vocabulary table reconciles. Failed builds remain isolated for diagnosis."),
            code(r),
            markdown("## Publish a verified immutable foundation\nPython rechecks persisted R outcomes because an R exception alone may not fail the job. Manifest-backed Delta reruns validate existing tables rather than overwriting unexplained data."),
            code(publish),
            markdown("## Curate Gold and activate the workshop foundation\nReconcile cohort/KPI outputs before success. Clinical definitions remain provisional until domain review. Participant/concurrency rehearsal is a separate acceptance gate."),
            code(gold),
            markdown("## Bind the reference experience\nCreate the Direct Lake model from the verified Gold contract and compare five DAX KPI measures with independent Spark aggregates. Bind the report and governed agent to the resolved model ID. Existing data remains reusable if tenant credentials or feature enablement block this stage. Browser rendering, agent answers and participant rehearsal still need separate acceptance."),
            code(references),
        ],
    }
