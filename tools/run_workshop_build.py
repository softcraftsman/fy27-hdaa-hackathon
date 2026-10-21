"""Bounded local overnight driver; production deployment uses the Fabric bootstrap."""

import argparse
import base64
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from uuid import UUID

import requests


ROOT = Path(__file__).resolve().parent.parent


class CapacityGuard:
    def __init__(self, tenant, capacity):
        self.tenant = str(UUID(tenant))
        self.capacity = str(UUID(capacity))
        self.environment = dict(os.environ, AZURE_CONFIG_DIR=str(ROOT / ".local" / "azure"),
                                AZURE_CORE_ENABLE_BROKER_ON_WINDOWS="false")
        self.az = shutil.which("az")
        if not self.az:
            raise RuntimeError("Azure CLI is required only for this local validation driver.")

    def cli(self, *arguments):
        result = subprocess.run([self.az, *arguments, "--output", "json"],
                                env=self.environment, capture_output=True, text=True, timeout=120)
        if result.returncode:
            raise RuntimeError("Isolated Azure CLI request failed; authenticate through workshop-az.ps1.")
        return json.loads(result.stdout)

    def token(self, audience):
        value = self.cli("account", "get-access-token", "--resource", audience)["accessToken"]
        claims = json.loads(base64.urlsafe_b64decode(value.split(".")[1] + "==="))
        if claims.get("tid", "").lower() != self.tenant:
            raise RuntimeError("Token tenant mismatch; refusing capacity changes.")
        return value

    def ensure_active(self):
        response = requests.get(
            "https://api.fabric.microsoft.com/v1/capacities",
            headers={"Authorization": "Bearer " + self.token("https://api.fabric.microsoft.com"),
                     "x-ms-fabric-skill": "sqldb-cli"}, timeout=90,
        )
        response.raise_for_status()
        matches = [entry for entry in response.json().get("value", [])
                   if entry["id"].lower() == self.capacity]
        if len(matches) != 1 or matches[0]["sku"] != "F8":
            raise RuntimeError("Approved F8 capacity cannot be uniquely verified; no changes made.")
        capacity = matches[0]
        if capacity["state"] == "Active":
            return {"state": "Active", "action": "NONE", "sku": "F8"}
        if capacity["state"] not in {"Paused", "Suspended", "Inactive"}:
            raise RuntimeError("Capacity is transitioning or unhealthy; no speculative mutation made.")
        resources = self.cli("resource", "list", "--resource-type", "Microsoft.Fabric/capacities")
        matches = [entry for entry in resources
                   if entry["name"].lower() == capacity["displayName"].lower()]
        if len(matches) != 1:
            raise RuntimeError("Cannot uniquely resolve approved capacity ARM resource for resume.")
        resource_id = matches[0]["id"]
        if not resource_id.lower().endswith("/providers/microsoft.fabric/capacities/"
                                             + capacity["displayName"].lower()):
            raise RuntimeError("Unexpected ARM capacity identity.")
        arm_token = self.token("https://management.azure.com/")
        # Resume only; never suspend or change SKU to clear throttling.
        resumed = requests.post(
            "https://management.azure.com" + resource_id + "/resume?api-version=2023-11-01",
            headers={"Authorization": "Bearer " + arm_token}, timeout=90,
        )
        if resumed.status_code not in {200, 202, 204}:
            raise RuntimeError(f"Capacity resume rejected: HTTP {resumed.status_code}.")
        for _ in range(30):
            time.sleep(20)
            response = requests.get(
                "https://api.fabric.microsoft.com/v1/capacities",
                headers={"Authorization": "Bearer " + self.token("https://api.fabric.microsoft.com"),
                         "x-ms-fabric-skill": "sqldb-cli"}, timeout=90,
            )
            response.raise_for_status()
            current = [entry for entry in response.json().get("value", [])
                       if entry["id"].lower() == self.capacity]
            if len(current) == 1 and current[0]["state"] == "Active":
                return {"state": "Active", "action": "RESUMED", "sku": "F8"}
        raise TimeoutError("Capacity resume is pending; do not issue duplicate resume requests.")


def is_clean_capacity_rejection(report):
    checks = report.get("checks", [])
    return (any(entry.get("check") == "api_error"
                and entry.get("http_status") == 429
                and entry.get("error_code") == "CapacityLimitExceeded" for entry in checks)
            and not any(entry.get("check") == "notebook_job_started" for entry in checks)
            and any(entry.get("check") == "cleanup_verified"
                    and entry.get("remaining_probe_item_count") == 0 for entry in checks))


def retry_window_open(deadline, deadline_utc, seconds=0):
    return (time.monotonic() + seconds < deadline
            and datetime.now(timezone.utc) + timedelta(seconds=seconds) < deadline_utc)


def wait_for_capacity(guard, deadline, deadline_utc):
    for _ in range(15):
        if not retry_window_open(deadline, deadline_utc, 60):
            raise TimeoutError("Capacity retry window ended before the next wait interval.")
        time.sleep(60)
        if not retry_window_open(deadline, deadline_utc):
            raise TimeoutError("Capacity retry window ended during suspension or waiting.")
        guard.ensure_active()


def drive(args):
    args.output.mkdir(parents=True, exist_ok=False)
    journal = {"status": "RUNNING", "started_utc": datetime.now(timezone.utc).isoformat(),
               "capacity_policy": "F8 only; resume paused; never cycle active capacity",
               "events": [], "stages": {}}
    state_path = args.output / "state.json"

    def event(name, **details):
        journal["events"].append({"time": datetime.now(timezone.utc).isoformat(),
                                  "event": name, **details})
        state_path.write_text(json.dumps(journal, indent=2), encoding="utf-8")
        print(json.dumps({"event": name, **details}), flush=True)

    guard = CapacityGuard(args.tenant, args.capacity)
    deadline = time.monotonic() + args.retry_hours * 3600
    deadline_utc = datetime.now(timezone.utc) + timedelta(hours=args.retry_hours)
    journal["retry_deadline_utc"] = deadline_utc.isoformat()

    def stage(name, flags):
        attempt = 0
        while True:
            if attempt and not retry_window_open(deadline, deadline_utc):
                raise TimeoutError("Capacity retry window ended; no new attempt started.")
            event("capacity", **guard.ensure_active())
            attempt += 1
            report = args.output / f"{name}-{attempt}.json"
            command = [sys.executable, str(ROOT / "tools" / "probe_fabric_sql_loading.py"),
                       "--tenant", args.tenant, "--workspace", args.workspace,
                       "--report", str(report), *flags]
            event("stage_started", stage=name, attempt=attempt)
            with (args.output / f"{name}-{attempt}.log").open("w", encoding="utf-8") as log:
                child = subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT)
                while child.poll() is None:
                    time.sleep(60)
                    if child.poll() is None:
                        try:
                            event("capacity", **guard.ensure_active())
                        except (RuntimeError, TimeoutError, subprocess.TimeoutExpired,
                                requests.RequestException) as error:
                            event("capacity_guard_error", error_class=type(error).__name__,
                                  detail="Stage remains monitored; no speculative capacity changes made.")
            if child.returncode == 0:
                journal["stages"][name] = {"status": "PASS", "report": str(report)}
                event("stage_passed", stage=name)
                return report
            evidence = json.loads(report.read_text(encoding="utf-8")) if report.exists() else {}
            if is_clean_capacity_rejection(evidence) and retry_window_open(deadline, deadline_utc, 900):
                event("waiting_capacity", stage=name, retry_seconds=900)
                wait_for_capacity(guard, deadline, deadline_utc)
                continue
            journal["stages"][name] = {"status": "FAIL", "report": str(report)}
            raise RuntimeError("Build stage failed or capacity retry window ended: " + name)

    vocabulary = ["--vocabulary", str(args.vocabulary),
                  "--vocabulary-parser-profile", str(args.parser_profile)]
    try:
        stage("parser", [*vocabulary, "--vocabulary-parser-only"])
        build = stage("omop100", [*vocabulary, "--sample", str(args.sample),
                                  "--convert", "--retain-on-success"])
        stage("delta100", ["--publish-from", str(build)])
        stage("delta100-rerun", ["--publish-from", str(build)])
        if args.rehearse_bootstrap:
            event("bootstrap_rehearsal_started", population=2500)
            rehearsal = args.output / "bootstrap2500.json"
            command = [
                sys.executable, str(ROOT / "tools" / "rehearse_fabric_bootstrap.py"),
                "--tenant", args.tenant, "--workspace", args.workspace, "--capacity", args.capacity,
                "--build-report", str(build), "--vocabulary", str(args.vocabulary),
                "--report", str(rehearsal), "--population", "2500",
            ]
            with (args.output / "bootstrap2500.log").open("w", encoding="utf-8") as log:
                completed = subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                                           timeout=18 * 3600)
            if completed.returncode:
                raise RuntimeError("Packaged 2500-patient bootstrap rehearsal failed; inspect its stages.")
            journal["stages"]["bootstrap2500"] = {"status": "PASS", "report": str(rehearsal)}
        journal["status"] = "PASS"
        event("proof_complete", limitation="Executed foundation stages only; Git sync, participant paths and clinical review remain separate gates.")
        return 0
    except (RuntimeError, TimeoutError, subprocess.TimeoutExpired,
            OSError, ValueError, requests.RequestException) as error:
        journal["status"] = "BLOCKED"
        event("stopped", error_class=type(error).__name__,
              detail="Inspect private stage logs and state. No capacity scaling or permission changes made.")
        return 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("tenant", "workspace", "capacity"):
        parser.add_argument("--" + name, required=True)
    for name in ("output", "vocabulary", "parser-profile", "sample"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--retry-hours", type=float, default=6)
    parser.add_argument("--rehearse-bootstrap", action="store_true",
                        help="After 100-patient gates, run packaged 2500-patient bootstrap and safe rerun.")
    args = parser.parse_args()
    if not 0 < args.retry_hours <= 12:
        parser.error("retry-hours must be greater than zero and at most 12.")
    return drive(args)


if __name__ == "__main__":
    raise SystemExit(main())
