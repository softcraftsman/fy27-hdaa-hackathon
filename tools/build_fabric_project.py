"""Package source into self-contained native Fabric Git artifacts before committing."""

import argparse
import json
from pathlib import Path
from uuid import UUID, uuid5


ROOT = Path(__file__).resolve().parent.parent
NAMESPACE = UUID("551c2ed8-e156-4cea-9369-c25a0ca1ca40")
BOOTSTRAP_ID = str(uuid5(NAMESPACE, "hdaa-bootstrap-notebook"))
PIPELINE_ID = str(uuid5(NAMESPACE, "hdaa-bootstrap-pipeline"))
FILES = [
    "fabric_bootstrap.py", "fabric_worker.py", "fabric_r_probe.R",
    "fabric_sql_loading_probe.R", "fabric_omop_conversion.R", "fabric_omop_publish.py",
    "HdaaProbeTokenCallback.java", "HdaaBulkCopyEvidence.java", "generate_synthea_sample.py",
    "validate_vocabulary.py", "merge_vocabulary_exports.py", "prepare_vocabulary_for_r.py",
    "hdaa_gold.py", "fabric_reference.py", "hdaa_lab_assets.py",
]
LAB_NAMES = ["HDAA Build Gold", "HDAA Hack Starter", "HDAA Lab 1 Starter", "HDAA Lab 1 Solution"]


def source_bundle():
    sources = {name: (ROOT / "tools" / name).read_text(encoding="utf-8") for name in FILES}
    sources["agent-instructions.md"] = (ROOT / "workshop" / "agent" / "instructions.md").read_text(
        encoding="utf-8"
    )
    for name in LAB_NAMES:
        sources[name + ".native.py"] = (
            ROOT / "workshop" / "notebooks" / (name + ".Notebook") / "notebook-content.py"
        ).read_text(encoding="utf-8")
    return sources


def platform(name, kind, logical_id):
    return {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
        "metadata": {"type": kind, "displayName": name},
        "config": {"version": "2.0", "logicalId": logical_id},
    }


def native_notebook(cells):
    lines = [
        "# Fabric notebook source", "",
        "# METADATA ********************", "",
        '# META {"kernel_info":{"name":"synapse_pyspark"}}', "",
    ]
    for kind, content, parameters in cells:
        if kind == "markdown":
            lines.extend(["# MARKDOWN ********************", ""])
            lines.extend("# " + line if line else "#" for line in content.splitlines())
        else:
            lines.extend(["# CELL ********************", "", content.rstrip()])
            if parameters:
                lines.extend(["", "# METADATA ********************", "",
                              '# META {"tags":["parameters"]}'])
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def bootstrap_cells(sources):
    return [
        ("markdown", "# HDAA workshop bootstrap\nRun from the bootstrap pipeline after Git sync. Supply the authorized vocabulary folder as configuration; credentials and physical workspace IDs are discovered at runtime.", False),
        ("code", 'config_json = ""', True),
        ("markdown", "## Versioned runtime\nThe source bundle travels with this notebook, so a new tenant needs no development computer, checkout scripts, or notebook resource preview feature. Source changes produce an isolated build identity.", False),
        ("code", "SOURCES = " + repr(sources), False),
        ("code", 'namespace = {"__name__": "hdaa_bootstrap_runtime"}\n'
         'exec(compile(SOURCES["fabric_bootstrap.py"], "fabric_bootstrap.py", "exec"), namespace)\n'
         'worker_namespace = {"__name__": "hdaa_worker_runtime"}\n'
         'exec(compile(SOURCES["fabric_worker.py"], "fabric_worker.py", "exec"), worker_namespace)', False),
        ("markdown", "## Discover and bind\nProvision only this release's schema-enabled lakehouse and staging SQL database. Bind the worker to physical IDs resolved in this workspace. Return those IDs to the next pipeline activity so preparation does not retain an idle Spark session throughout conversion.", False),
        ("code", 'import json\nimport notebookutils\n'
         'result = namespace["bootstrap"](config_json, SOURCES, worker_namespace["worker_document"], notebookutils)\n'
         'if result.get("status") != "READY":\n'
         '    raise RuntimeError("Workshop resources were not prepared.")\n'
         'notebookutils.notebook.exit(json.dumps(result))', False),
    ]


def bootstrap_document(sources):
    return {
        "nbformat": 4, "nbformat_minor": 5,
        "metadata": {
            "kernelspec": {"display_name": "Synapse PySpark", "language": "python",
                           "name": "synapse_pyspark"}, "language_info": {"name": "python"},
        },
        "cells": [
            {"cell_type": kind, "metadata": {"tags": ["parameters"]} if parameters else {},
             **({"execution_count": None, "outputs": []} if kind == "code" else {}),
             "source": (content.rstrip() + "\n").splitlines(keepends=True)}
            for kind, content, parameters in bootstrap_cells(sources)
        ],
    }


def pipeline_document(notebook_id=BOOTSTRAP_ID, workspace_id="00000000-0000-0000-0000-000000000000"):
    return {
        "properties": {
            "concurrency": 1,
            "parameters": {"config_json": {"type": "String", "defaultValue": ""}},
            "activities": [{
                "name": "Prepare_release", "type": "TridentNotebook",
                "dependsOn": [],
                "policy": {"timeout": "0.08:00:00", "retry": 0, "retryIntervalInSeconds": 30,
                           "secureInput": True, "secureOutput": True},
                "typeProperties": {
                    "notebookId": notebook_id,
                    "workspaceId": workspace_id,
                    "parameters": {
                        "config_json": {"value": {"value": "@pipeline().parameters.config_json",
                                                  "type": "Expression"}, "type": "string"},
                    },
                },
            }, {
                "name": "Build_and_validate_workshop", "type": "TridentNotebook",
                "dependsOn": [{"activity": "Prepare_release", "dependencyConditions": ["Succeeded"]}],
                "policy": {"timeout": "0.08:00:00", "retry": 0, "retryIntervalInSeconds": 30,
                           "secureInput": True, "secureOutput": True},
                "typeProperties": {
                    "notebookId": {
                        "value": "@json(activity('Prepare_release').output.result.exitValue).worker",
                        "type": "Expression",
                    },
                    "workspaceId": {
                        "value": "@json(activity('Prepare_release').output.result.exitValue).workspace",
                        "type": "Expression",
                    },
                },
            }],
        },
    }


def artifacts(sources):
    return {
        "HDAA Bootstrap.Notebook/.platform":
            json.dumps(platform("HDAA Bootstrap", "Notebook", BOOTSTRAP_ID), indent=2) + "\n",
        "HDAA Bootstrap.Notebook/notebook-content.py": native_notebook(bootstrap_cells(sources)),
        "HDAA Workshop Bootstrap.DataPipeline/.platform":
            json.dumps(platform("HDAA Workshop Bootstrap", "DataPipeline", PIPELINE_ID), indent=2) + "\n",
        "HDAA Workshop Bootstrap.DataPipeline/pipeline-content.json":
            json.dumps(pipeline_document(), indent=2) + "\n",
    }


def build(check=False):
    sources = source_bundle()
    expected = artifacts(sources)
    stale = []
    for relative, content in expected.items():
        path = ROOT / "fabric" / Path(relative)
        if check:
            if not path.exists() or path.read_text(encoding="utf-8") != content:
                stale.append(relative)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8", newline="\n")
    if stale:
        raise RuntimeError("Rebuild stale Fabric artifacts before committing: " + ", ".join(stale))
    return len(expected)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    print(json.dumps({"status": "PASS", "artifacts": build(args.check)}))
