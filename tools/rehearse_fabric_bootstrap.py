"""Deploy and exercise packaged bootstrap code in the approved development workspace."""

import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time

import requests

from build_fabric_project import bootstrap_document, pipeline_document, source_bundle
from fabric_bootstrap import FabricAPI, fingerprint, ipynb_definition
from run_workshop_build import CapacityGuard


def rehearse(args):
    if args.report.exists():
        raise FileExistsError("Bootstrap rehearsal report already exists.")
    prior = json.loads(args.build_report.read_text(encoding="utf-8"))
    checks = prior.get("checks", [])
    retained = [entry for entry in checks if entry.get("check") == "retained_build_verified"]
    if (len(retained) != 1 or not any(entry.get("check") == "omop_build_verified"
                                    and entry.get("converted") is True for entry in checks)):
        raise ValueError("Bootstrap rehearsal requires a retained, validated source proof.")
    houses = [item for item in retained[0]["items"] if item["type"] == "Lakehouse"]
    if len(houses) != 1:
        raise ValueError("Validated input lakehouse identity is ambiguous.")
    guard = CapacityGuard(args.tenant, args.capacity)
    guard.ensure_active()
    api = FabricAPI(args.workspace, lambda: guard.token("https://api.fabric.microsoft.com"))
    house = api.request("GET", f"/workspaces/{args.workspace}/items/{houses[0]['id']}").json()
    if house["type"] != "Lakehouse" or house["displayName"] != houses[0]["displayName"]:
        raise ValueError("Retained source lakehouse identity changed.")
    manifest_bytes = (args.vocabulary / "merge-manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    uploaded = {entry["table"]: entry for entry in checks
                if entry.get("check") == "vocabulary_uploaded"}
    if (set(uploaded) != set(manifest.get("tables", {}))
            or any(uploaded[name]["sha256"] != details["sha256"]
                   or uploaded[name]["bytes"] != details["bytes"]
                   for name, details in manifest["tables"].items())):
        raise ValueError("Vocabulary source manifest differs from the validated upload.")
    uri = (f"abfss://{args.workspace}@onelake.dfs.fabric.microsoft.com/"
           f"{house['id']}/Files/r-compat/vocabulary")
    url = (f"https://onelake.dfs.fabric.microsoft.com/{args.workspace}/{house['id']}"
           "/Files/r-compat/vocabulary/merge-manifest.json")
    headers = {"Authorization": "Bearer " + guard.token("https://storage.azure.com/"),
               "x-ms-version": "2021-06-08"}
    existing = requests.get(url, headers=headers, timeout=90, allow_redirects=False)
    if existing.status_code == 404:
        created = requests.put(url, params={"resource": "file"},
                               headers={**headers, "If-None-Match": "*"},
                               timeout=90, allow_redirects=False)
        created.raise_for_status()
        appended = requests.patch(url, params={"action": "append", "position": 0},
                                  headers=headers, data=manifest_bytes, timeout=90, allow_redirects=False)
        appended.raise_for_status()
        flushed = requests.patch(url, params={"action": "flush", "position": len(manifest_bytes)},
                                 headers=headers, timeout=90, allow_redirects=False)
        flushed.raise_for_status()
        existing = requests.get(url, headers=headers, timeout=90, allow_redirects=False)
    existing.raise_for_status()
    if hashlib.sha256(existing.content).digest() != hashlib.sha256(manifest_bytes).digest():
        raise ValueError("Existing vocabulary manifest is unowned or changed; refusing overwrite.")
    sources = source_bundle()
    config = {"release": "overnight_workshop", "population": args.population,
              "as_of": "2026-10-01", "seed": 20261109, "vocabulary_uri": uri}
    name = "HDAA_Rehearsal_" + fingerprint(config, sources)[:12]
    notebook = api.ensure_item(name + "_Bootstrap", "Notebook", "notebooks",
                               {"definition": ipynb_definition(bootstrap_document(sources))})
    pipeline_content = json.dumps(pipeline_document(notebook["id"], args.workspace)).encode()
    pipeline = api.ensure_item(name + "_Pipeline", "DataPipeline", "dataPipelines", {
        "definition": {"parts": [{"path": "pipeline-content.json",
                                  "payload": base64.b64encode(pipeline_content).decode(),
                                  "payloadType": "InlineBase64"}]},
    })
    report = {"status": "RUNNING", "started_utc": datetime.now(timezone.utc).isoformat(),
              "pipeline": pipeline["id"], "bootstrap": notebook["id"], "runs": [],
              "git_sync_rebinding_verified": False,
              "scope": "Same packaged code via REST rehearsal; does not prove Git sync in a new tenant."}
    args.report.parent.mkdir(parents=True, exist_ok=True)

    def save():
        args.report.write_text(json.dumps(report, indent=2), encoding="utf-8")

    save()
    for number in range(2):
        prefix = f"/workspaces/{args.workspace}/items/{pipeline['id']}/jobs/instances"
        active = [job for job in api.pages(prefix)
                  if job.get("status") in {"NotStarted", "InProgress"}]
        if active:
            raise RuntimeError("A rehearsal pipeline is already active; no duplicate run started.")
        response = api.request("POST", prefix + "?jobType=Pipeline",
                               {"executionData": {"parameters": {"config_json": json.dumps(config)}}})
        location = response.headers["Location"]
        report["runs"].append({"number": number + 1, "location": location, "status": "RUNNING"})
        save()
        deadline = time.monotonic() + 8 * 3600
        while time.monotonic() < deadline:
            job = api.request("GET", location).json()
            if job["status"] in {"Completed", "Failed", "Cancelled", "Deduped"}:
                report["runs"][-1]["status"] = job["status"]
                save()
                if job["status"] != "Completed":
                    report["status"] = "FAIL"
                    save()
                    raise RuntimeError("Bootstrap pipeline failed; inspect notebook and persisted aggregate stages.")
                break
            guard.ensure_active()
            time.sleep(60)
        else:
            raise TimeoutError("Bootstrap job remains active; do not delete resources or replay.")
    report["status"] = "PASS"
    report["completed_utc"] = datetime.now(timezone.utc).isoformat()
    save()
    print(json.dumps({"status": "PASS", "pipeline": pipeline["id"], "runs": 2,
                      "git_sync_rebinding_verified": False}), flush=True)
    return 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("tenant", "workspace", "capacity"):
        parser.add_argument("--" + name, required=True)
    for name in ("build-report", "vocabulary", "report"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--population", type=int, default=2500)
    raise SystemExit(rehearse(parser.parse_args()))
