#!/usr/bin/env python3
"""Docker GPU host smoke (closes the Notebook 32 evidence gap ONLY when run on a real host).

Run on the NVIDIA Docker host after `docker compose -f deployment/docker/compose.gpu.yaml up -d`:

    SQLSMITH_SMOKE_KEY=<alice's key from SQLSMITH_API_KEYS> python scripts/gpu_host_smoke.py

Writes `gpu_host_smoke_evidence.json`. Attach it, plus `nvidia-smi` and `docker info` output,
to the PR that changes the GPU container status. Stdlib only; loopback only.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import platform
import sys
import urllib.error
import urllib.request

URL = "http://127.0.0.1:8077"


def fetch(path, body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        URL + path,
        data=data,
        method="POST" if data else "GET",
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    try:
        with urllib.request.urlopen(req, timeout=180) as resp:
            return resp.status, resp.read().decode()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read().decode()


def main() -> int:
    key = os.environ.get("SQLSMITH_SMOKE_KEY", "")
    tenant = os.environ.get("SQLSMITH_SMOKE_TENANT", "alpha")
    if len(key) < 24:
        print("Set SQLSMITH_SMOKE_KEY to a configured API key (>= 24 chars)", file=sys.stderr)
        return 2
    ready_status, ready_raw = fetch("/ready")
    ready = json.loads(ready_raw) if ready_raw.startswith("{") else {}
    q = {"question": "How many customers are there?"}
    unauth, _ = fetch("/v1/generate-execute", q)
    positive, positive_raw = fetch(
        "/v1/generate-execute", q, {"X-API-Key": key, "X-Tenant-Id": tenant}
    )
    metrics_status, metrics_raw = fetch("/metrics", headers={"X-API-Key": key})
    backend = ready.get("backend", {})
    evidence = {
        "utc": dt.datetime.now(dt.UTC).isoformat(),
        "host": platform.node(),
        "gpu_container_ready": ready_status == 200
        and backend.get("backend") == "qwen"
        and backend.get("model_loaded") is True,
        "adapter_sha256": backend.get("adapter_sha256"),
        "positive_request_http": positive,
        "positive_request_handled": positive in (200, 422),  # 422 = model SQL denied by policy
        "unauthenticated_http": unauth,
        "auth_denied": unauth == 401,
        "metrics_ok": metrics_status == 200 and "sqlsmith_requests_total" in metrics_raw,
        "positive_response_excerpt": positive_raw[:300],
        "production_approved": False,
    }
    evidence["docker_gpu_host_evidence_valid"] = all(
        evidence[k]
        for k in ("gpu_container_ready", "positive_request_handled", "auth_denied", "metrics_ok")
    )
    with open("gpu_host_smoke_evidence.json", "w", encoding="utf-8") as fh:
        json.dump(evidence, fh, indent=2)
    print(json.dumps(evidence, indent=2))
    return 0 if evidence["docker_gpu_host_evidence_valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
