"""Fabric-native bootstrap orchestration; no Azure CLI or developer files at runtime."""

import base64
import hashlib
import json
import re
from pathlib import Path
import tempfile
import time
from urllib.parse import urlparse
from uuid import UUID


API = "https://api.fabric.microsoft.com/v1"


def configuration(value):
    config = json.loads(value) if isinstance(value, str) else dict(value)
    required = {"release", "vocabulary_uri"}
    if not required.issubset(config):
        raise ValueError("Configure release and licensed vocabulary_uri pipeline parameters.")
    if not re.fullmatch("[a-z][a-z0-9_]{0,39}", config["release"]):
        raise ValueError("release must be a short lowercase identifier.")
    parsed = urlparse(config["vocabulary_uri"])
    parts = parsed.path.strip("/").split("/")
    if (parsed.scheme != "abfss" or parsed.netloc.split("@")[-1]
            != "onelake.dfs.fabric.microsoft.com" or len(parts) < 3 or parts[1] != "Files"):
        raise ValueError("vocabulary_uri must be an authorized OneLake Files folder.")
    if parsed.query or parsed.fragment or ".." in parsed.path.split("/"):
        raise ValueError("Vocabulary URI must not contain credentials or parent traversal.")
    workspace, host = parsed.netloc.split("@")
    UUID(workspace)
    UUID(parsed.path.strip("/").split("/")[0])
    if host != "onelake.dfs.fabric.microsoft.com":
        raise ValueError("Unsupported vocabulary host.")
    config.setdefault("population", 2500)
    config.setdefault("as_of", "2026-10-01")
    config.setdefault("seed", 20261109)
    if type(config["population"]) is not int or not 1 <= config["population"] <= 10000:
        raise ValueError("population must be an integer between 1 and 10000.")
    if config["seed"] != 20261109 or config["as_of"] != "2026-10-01":
        raise ValueError("This release supports only the validated fixed seed and as-of date.")
    if set(config) != {"release", "vocabulary_uri", "population", "as_of", "seed"}:
        raise ValueError("Unknown bootstrap configuration field.")
    return config


class FabricAPI:
    def __init__(self, workspace, token_provider, *, sleep=time.sleep, clock=time.monotonic,
                 default_skill="spark-cli"):
        self.workspace = str(UUID(workspace))
        self.token_provider = token_provider
        self.sleep = sleep
        self.clock = clock
        self.default_skill = default_skill

    def request(self, method, path, body=None, *, expected=(200, 201, 202, 204), skill=None):
        import requests

        url = path if path.startswith("https://") else API + path
        parsed = urlparse(url)
        prefix = "/v1/workspaces/" + self.workspace
        if (parsed.scheme != "https" or parsed.netloc != "api.fabric.microsoft.com"
                or not (parsed.path == prefix or parsed.path.startswith(prefix + "/")
                        or parsed.path.startswith("/v1/operations/"))):
            raise ValueError("Fabric request outside the target workspace.")
        if skill is None:
            skill = self.default_skill
            for collection, owner in (("sqlDatabases", "sqldb-cli"),
                                      ("dataPipelines", "pipeline-migration"),
                                      ("semanticModels", "semantic-model-authoring"),
                                      ("notebooks", "spark-cli"), ("lakehouses", "spark-cli")):
                if "/" + collection in parsed.path:
                    skill = owner
        for attempt in range(5):
            response = requests.request(
                method, url, json=body,
                headers={"Authorization": "Bearer " + self.token_provider(),
                         "x-ms-fabric-skill": skill},
                timeout=90, allow_redirects=False,
            )
            if response.status_code in expected:
                return response
            code = "Unspecified"
            if "json" in response.headers.get("Content-Type", ""):
                code = response.json().get("errorCode", code)
            # Never blindly replay a mutating request after a transport or 5xx ambiguity.
            if response.status_code == 429 and attempt < 4:
                delay = response.headers.get("Retry-After", str(60 * (attempt + 1)))
                try:
                    seconds = int(delay)
                except ValueError:
                    raise RuntimeError("Unsupported throttle retry header; inspect Fabric monitoring.") from None
                if not 0 <= seconds <= 900:
                    raise RuntimeError("Throttle recovery exceeds the bounded retry window.")
                self.sleep(seconds)
                continue
            raise RuntimeError(f"Fabric HTTP {response.status_code}: {code}; no row values logged.")

    def pages(self, path):
        values = []
        while path:
            data = self.request("GET", path).json()
            values.extend(data.get("value", []))
            path = data.get("continuationUri")
        return values

    def complete(self, response, timeout=900):
        if response.status_code != 202:
            return response.json() if response.content else {}
        location = response.headers["Location"]
        request = getattr(response, "request", None)
        skill = request.headers.get("x-ms-fabric-skill") if request is not None else None
        deadline = self.clock() + timeout
        while self.clock() < deadline:
            self.sleep(5)
            state = self.request("GET", location, skill=skill)
            data = state.json()
            status = data.get("status")
            if status == "Succeeded":
                return self.request("GET", location.split("?")[0].rstrip("/") + "/result",
                                    skill=skill).json()
            if status in {"Failed", "Cancelled"}:
                raise RuntimeError("Fabric item operation failed; inspect the operation in Fabric.")
        raise TimeoutError("Fabric operation is still pending; do not start a duplicate deployment.")

    def ensure_item(self, name, kind, collection, extra=None):
        prefix = f"/workspaces/{self.workspace}"
        matches = [item for item in self.pages(prefix + "/items")
                   if item.get("displayName") == name]
        if len(matches) > 1 or matches and matches[0]["type"] != kind:
            raise RuntimeError("Conflicting bootstrap item identity; explicit review required.")
        if matches:
            return matches[0]
        return self.complete(self.request("POST", prefix + "/" + collection,
                                         {"displayName": name, **(extra or {})}))


def fingerprint(config, sources):
    identity = {"config": config, "sources": {
        name: hashlib.sha256(value.encode("utf-8")).hexdigest()
        for name, value in sorted(sources.items())
    }}
    return hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()


def ipynb_definition(document):
    return {"format": "ipynb", "parts": [{
        "path": "notebook-content.ipynb",
        "payload": base64.b64encode(json.dumps(document).encode("utf-8")).decode("ascii"),
        "payloadType": "InlineBase64",
    }]}


def bootstrap(config_json, sources, worker_factory, notebookutils, *, wait_for_worker=False):
    config = configuration(config_json)
    with tempfile.TemporaryDirectory(prefix="hdaa-vocabulary-manifest-") as temporary:
        path = Path(temporary) / "merge-manifest.json"
        if not notebookutils.fs.cp(config["vocabulary_uri"].rstrip("/") + "/merge-manifest.json",
                                   "file:" + str(path)):
            raise RuntimeError("Licensed vocabulary manifest is not accessible to the pipeline identity.")
        manifest_bytes = path.read_bytes()
    manifest = json.loads(manifest_bytes)
    if manifest.get("merge_status") != "PASS":
        raise ValueError("Licensed vocabulary must have a successful full merge manifest.")
    config["vocabulary_manifest_sha256"] = hashlib.sha256(manifest_bytes).hexdigest()
    context = notebookutils.runtime.context
    workspace = str(UUID(context["currentWorkspaceId"]))
    api = FabricAPI(workspace, lambda: notebookutils.credentials.getToken("pbi"))
    target = api.request("GET", f"/workspaces/{workspace}").json()
    if not target.get("capacityId"):
        raise RuntimeError("Assign an enabled Fabric capacity before running bootstrap.")
    identity = fingerprint(config, sources)
    name = "HDAA_" + config["release"] + "_" + identity[:10]
    lakehouse = api.ensure_item(name + "_LH", "Lakehouse", "lakehouses",
                               {"creationPayload": {"enableSchemas": True}})
    details = api.request("GET", f"/workspaces/{workspace}/lakehouses/{lakehouse['id']}").json()
    if details.get("properties", {}).get("defaultSchema") != "dbo":
        raise RuntimeError("Bootstrap requires a schema-enabled lakehouse.")
    database = api.ensure_item(name + "_SQL", "SQLDatabase", "sqlDatabases")
    sql = api.request("GET", f"/workspaces/{workspace}/sqlDatabases/{database['id']}").json()
    properties = sql["properties"]
    jdbc = ("jdbc:sqlserver://" + properties["serverFqdn"].replace(",", ":")
            + ";databaseName=" + properties["databaseName"]
            + ";encrypt=true;trustServerCertificate=false;loginTimeout=30")
    prefix = f"/workspaces/{workspace}"
    document = worker_factory(config, sources, workspace, lakehouse, jdbc, identity)
    definition = ipynb_definition(document)
    worker = api.ensure_item(name + "_Build", "Notebook", "notebooks", {"definition": definition})
    if not wait_for_worker:
        return {"status": "READY", "workspace": workspace, "lakehouse": lakehouse["id"],
                "worker": worker["id"], "build_identity": identity,
                "limitation": "Prepared only; the pipeline worker activity must pass every validation gate."}
    # Source identity is part of the worker name. Never silently replace code for an active run.
    jobs = api.pages(prefix + f"/items/{worker['id']}/jobs/instances")
    active = [job for job in jobs if job.get("status") in {"NotStarted", "InProgress", "Deduped"}]
    if len(active) > 1:
        raise RuntimeError("Multiple worker jobs are active; explicit review required.")
    if active:
        job_id = active[0]["id"]
    else:
        response = api.request("POST", prefix + f"/items/{worker['id']}/jobs/instances?jobType=RunNotebook")
        job_id = response.headers["Location"].split("?")[0].rstrip("/").split("/")[-1]
        UUID(job_id)
    deadline = time.monotonic() + 6 * 3600
    while time.monotonic() < deadline:
        job = api.request("GET", prefix + f"/items/{worker['id']}/jobs/instances/{job_id}").json()
        status = job["status"]
        if status == "Completed":
            return {"status": "PASS", "workspace": workspace, "lakehouse": lakehouse["id"],
                    "worker": worker["id"], "build_identity": identity,
                    "limitation": "Participant permissions, tenant licenses and concurrent rehearsal remain separate gates."}
        if status in {"Failed", "Cancelled"}:
            raise RuntimeError("HDAA worker failed; inspect its aggregate build stage. Reruns never reset shared data.")
        time.sleep(30)
    raise TimeoutError("Worker still active; rerun bootstrap to reattach rather than duplicate work.")
