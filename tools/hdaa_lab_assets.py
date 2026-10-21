"""Convert trusted, bundled native HDAA notebook strings without repository access.

The caller supplies source strings/resources and performs Fabric item creation.
This module performs no I/O, cloud calls, execution, or permission changes.
"""

import ast
from copy import deepcopy
from datetime import date
import hashlib
import json
import re
from uuid import UUID


CONTRACT_VERSION = "hdaa-native-lab-assets-v1"
NATIVE_SOURCE_PATHS = {
    name: rf"workshop\notebooks\{name}.Notebook\notebook-content.py"
    for name in (
        "HDAA Build Gold", "HDAA Hack Starter",
        "HDAA Lab 1 Starter", "HDAA Lab 1 Solution",
    )
}
READ_ONLY_SHARED_DEFAULTS = frozenset({"HDAA Hack Starter"})
RESOURCE_FILES = ()
_MARKER = re.compile(r"^# (METADATA|MARKDOWN|CELL) \*+[ \t]*$", re.MULTILINE)
_WORKSPACE_EXPRESSION = '__import__("notebookutils").runtime.context["currentWorkspaceName"]'


def _metadata(text):
    lines = []
    for line in text.strip().splitlines():
        if line.startswith("# META "):
            lines.append(line[len("# META "):])
        elif line.strip():
            raise ValueError("Unexpected content in native notebook metadata.")
    try:
        value = json.loads("\n".join(lines))
    except json.JSONDecodeError as error:
        raise ValueError("Malformed native notebook metadata.") from error
    if not isinstance(value, dict):
        raise ValueError("Native notebook metadata must be an object.")
    return value


def native_document(display_name, native_source):
    """Parse native text to nbformat 4.5, retaining code, Markdown and metadata."""
    if not isinstance(native_source, str):
        raise ValueError("Each native source must be a UTF-8-decoded string.")
    text = native_source.lstrip("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    sections = _MARKER.split(text)
    if sections[0].strip() != "# Fabric notebook source":
        raise ValueError("Expected a Fabric notebook source header.")
    document = {
        "nbformat": 4, "nbformat_minor": 5, "metadata": {}, "cells": [],
    }
    for kind, payload in zip(sections[1::2], sections[2::2]):
        if kind == "METADATA":
            target = document["cells"][-1]["metadata"] if document["cells"] else document["metadata"]
            target.update(_metadata(payload))
            continue
        lines = payload.strip("\n").splitlines()
        if kind == "MARKDOWN":
            converted = []
            for line in lines:
                if line.startswith("# "):
                    converted.append(line[2:])
                elif line in ("#", ""):
                    converted.append("")
                else:
                    raise ValueError("Native Markdown lines must have comment prefixes.")
            lines = converted
        else:
            lines = [line[len("# MAGIC "):] if line.startswith("# MAGIC ") else line
                     for line in lines]
        content = "\n".join(lines) + ("\n" if lines else "")
        index = len(document["cells"])
        cell = {
            "id": hashlib.sha256(f"{display_name}:{index}".encode()).hexdigest()[:16],
            "cell_type": "markdown" if kind == "MARKDOWN" else "code",
            "metadata": {}, "source": content.splitlines(keepends=True),
        }
        if kind == "CELL":
            cell.update(execution_count=None, outputs=[])
        document["cells"].append(cell)
    if not document["cells"]:
        raise ValueError("Native notebook has no cells.")
    document["metadata"].setdefault("kernelspec", {
        "name": "synapse_pyspark", "display_name": "Synapse PySpark", "language": "python",
    })
    document["metadata"].setdefault("language_info", {"name": "python"})
    return document


def _binding(binding):
    required = {"workspace_id", "lakehouse_id", "lakehouse_name",
                "omop_schema", "gold_schema", "as_of"}
    if not isinstance(binding, dict) or not required.issubset(binding):
        raise ValueError("Binding requires workspace/Lakehouse IDs/name, OMOP/Gold schemas and as_of.")
    value = deepcopy(binding)
    for key in ("workspace_id", "lakehouse_id"):
        try:
            value[key] = str(UUID(value[key]))
        except (TypeError, ValueError, AttributeError) as error:
            raise ValueError(f"Invalid binding {key}.") from error
    for key in ("lakehouse_name", "workspace_name"):
        if key in value and (not isinstance(value[key], str) or not value[key]
                             or "`" in value[key] or any(ord(c) < 32 for c in value[key])):
            raise ValueError(f"Invalid binding {key}.")
    for key, prefix in (("omop_schema", "omop_"), ("gold_schema", "gold_")):
        if (not isinstance(value[key], str) or not re.fullmatch(r"[a-z][a-z0-9_]*", value[key])
                or not value[key].startswith(prefix)):
            raise ValueError(f"Invalid binding {key}.")
    try:
        if date.fromisoformat(value["as_of"]).isoformat() != value["as_of"]:
            raise ValueError("Use an ISO date.")
    except (TypeError, ValueError) as error:
        raise ValueError("Invalid binding as_of.") from error
    return value


def _parameters(cell, binding, shared_default):
    if cell["cell_type"] != "code" or "parameters" not in cell["metadata"].get("tags", []):
        return
    source = "".join(cell["source"])
    try:
        tree = ast.parse(source)
    except SyntaxError as error:
        raise ValueError("Parameter cells must contain ordinary Python assignments.") from error
    values = {
        "source_lakehouse": repr(binding["lakehouse_name"]),
        "source_omop_schema": repr(binding["omop_schema"]),
        "source_schema": repr(binding["omop_schema"]),
        "source_gold_schema": repr(binding["gold_schema"]),
        "as_of": repr(binding["as_of"]),
    }
    if "workspace_name" in binding:
        values["source_workspace"] = repr(binding["workspace_name"])
    elif shared_default:
        # This fixture runs in the resolved organizer workspace; writable labs do not.
        values["source_workspace"] = _WORKSPACE_EXPRESSION
    lines = source.splitlines(keepends=True)
    for node in reversed(tree.body):
        if (not isinstance(node, ast.Assign) or len(node.targets) != 1
                or not isinstance(node.targets[0], ast.Name)
                or not isinstance(node.value, ast.Constant)
                or not isinstance(node.value.value, str)):
            continue
        name = node.targets[0].id
        expected = "2026-10-01" if name == "as_of" else ""
        if name not in values or node.value.value != expected:
            continue
        if node.lineno != node.end_lineno:
            raise ValueError("Environment-default assignments must occupy one line.")
        line = lines[node.lineno - 1]
        lines[node.lineno - 1] = (
            line[:node.value.col_offset] + values[name] + line[node.value.end_col_offset:])
    cell["source"] = "".join(lines).splitlines(keepends=True)


def _check_read_only(document):
    # A conservative regression tripwire for trusted repository code, not a sandbox.
    # Future changes to this fixture require review before adding shared defaults.
    sql_write = re.compile(r"\b(CREATE|DROP|ALTER|INSERT|UPDATE|DELETE|MERGE|TRUNCATE|GRANT|REVOKE)\b",
                           re.IGNORECASE)
    write_calls = {"write", "saveAsTable", "insertInto", "publish_gold", "build_gold",
                   "save", "saveAsTextFile", "run", "runMultiple"}
    for cell in document["cells"]:
        if cell["cell_type"] != "code":
            continue
        text = "".join(cell["source"])
        if text.lstrip().startswith("%%sql"):
            unsafe = sql_write.search(text) is not None
        else:
            try:
                tree = ast.parse(text)
            except SyntaxError as error:
                raise ValueError("Review unsupported magic/code before binding a shared fixture.") from error
            unsafe = False
            for node in ast.walk(tree):
                if isinstance(node, ast.Attribute) and node.attr in write_calls:
                    unsafe = True
                if isinstance(node, ast.Call):
                    if isinstance(node.func, ast.Name) and node.func.id in write_calls:
                        unsafe = True
                    if (isinstance(node.func, ast.Attribute) and node.func.attr == "sql"
                            and node.args):
                        strings = " ".join(n.value for n in ast.walk(node.args[0])
                                           if isinstance(n, ast.Constant) and isinstance(n.value, str))
                        unsafe = unsafe or sql_write.search(strings) is not None
        if unsafe:
            raise ValueError("Read-only fixture contains a potential write; leave it unbound and review.")


def _embedded_helper(document):
    for cell in document["cells"]:
        source = "".join(cell["source"])
        if cell["cell_type"] != "code" or "_hdaa_library_source" not in source:
            continue
        for node in ast.parse(source).body:
            if (isinstance(node, ast.Assign) and len(node.targets) == 1
                    and isinstance(node.targets[0], ast.Name)
                    and node.targets[0].id == "_hdaa_library_source"
                    and isinstance(node.value, ast.Constant)
                    and isinstance(node.value.value, str)):
                return hashlib.sha256(node.value.value.encode()).hexdigest()
    raise ValueError("Missing embedded Gold helper; regenerate the native source bundle.")


def lab_documents(native_sources, binding):
    """Return {display_name: ipynb_document} for the four existing HDAA notebooks.

    native_sources must map the exact NATIVE_SOURCE_PATHS keys to native strings.
    Only the explicitly read-only Hack Starter gets shared Lakehouse metadata.
    Writable starter/solution/builder notebooks remain unbound for participant setup.
    Source read parameters are filled only where an original known default exists;
    participant writable names/paths are never set or changed.
    """
    if not isinstance(native_sources, dict) or set(native_sources) != set(NATIVE_SOURCE_PATHS):
        raise ValueError("Supply all four exact HDAA display-name/source-string entries.")
    binding = _binding(binding)
    result, helper_hashes = {}, set()
    for name in NATIVE_SOURCE_PATHS:
        document = native_document(name, native_sources[name])
        helper_hash = _embedded_helper(document)
        helper_hashes.add(helper_hash)
        shared_default = name in READ_ONLY_SHARED_DEFAULTS
        if shared_default:
            _check_read_only(document)
        dependencies = document["metadata"].setdefault("dependencies", {})
        dependencies.pop("lakehouse", None)
        if shared_default:
            dependencies["lakehouse"] = {
                "default_lakehouse": binding["lakehouse_id"],
                "default_lakehouse_name": binding["lakehouse_name"],
                "default_lakehouse_workspace_id": binding["workspace_id"],
            }
        for cell in document["cells"]:
            _parameters(cell, binding, shared_default)
        document["metadata"]["hdaa_lab_assets"] = {
            "contract_version": CONTRACT_VERSION,
            "source_sha256": hashlib.sha256(native_sources[name].encode()).hexdigest(),
            "embedded_helper_sha256": helper_hash,
            "shared_default_lakehouse": shared_default,
            "requires_participant_lakehouse": not shared_default,
            "resources_required": list(RESOURCE_FILES),
            "setup": (
                "Read-only organizer fixture; copying to another workspace requires source-name review."
                if shared_default else
                "Save a participant copy; attach a different writable participant Lakehouse and "
                "set the shared source_workspace from the access card. Never attach shared data "
                "as the writable target."
            ),
        }
        result[name] = document
    if len(helper_hashes) != 1:
        raise ValueError("Incoherent source bundle: embedded Gold helper versions differ.")
    return result
