#!/usr/bin/env python3
"""Black-box smoke test of a running CPU gateway (local process or container). Stdlib only.

    sqlsmith serve &                      # or: docker compose -f deployment/docker/compose.local.yaml up -d
    python scripts/smoke_local.py [--url http://127.0.0.1:8077] [--wait 30]

Uses the demo session (local/ci only) to obtain the per-process synthetic keys.
Exits non-zero on the first failed expectation.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request


def call(url: str, path: str, body: dict | None = None, headers: dict | None = None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        url + path,
        data=data,
        method="POST" if data else "GET",
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read().decode()
            return resp.status, (json.loads(raw) if raw.startswith(("{", "[")) else raw)
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode()
        return exc.code, (json.loads(raw) if raw.startswith("{") else raw)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8077")
    ap.add_argument("--wait", type=float, default=30.0, help="seconds to wait for /health")
    args = ap.parse_args()
    url = args.url.rstrip("/")

    deadline = time.monotonic() + args.wait
    while True:
        try:
            if call(url, "/health")[0] == 200:
                break
        except OSError:
            pass
        if time.monotonic() > deadline:
            print("FAIL: service did not become healthy", file=sys.stderr)
            return 1
        time.sleep(0.5)

    _, health = call(url, "/health")
    if not isinstance(health, dict) or health.get("service") != "sqlsmith":
        print(f"FAIL: {url} is not a SQLSmith gateway", file=sys.stderr)
        return 1
    session = call(url, "/demo/session")[1]
    if not isinstance(session, dict) or not session.get("principals"):
        print("FAIL: demo session unavailable (needs SQLSMITH_ENV=local/ci/demo)", file=sys.stderr)
        return 1
    keys = {p["subject"]: (p["api_key"], p["tenant"]) for p in session["principals"]}

    def h(subject, tenant=None):
        key, bound = keys[subject]
        return {"X-API-Key": key, "X-Tenant-Id": tenant or bound}

    q = "/v1/generate-execute"
    public_demo = session.get("environment") == "demo"
    metrics_alice = call(url, "/metrics", headers={"X-API-Key": keys["alice"][0]})
    checks = [
        ("health", call(url, "/health")[0] == 200),
        ("ready", call(url, "/ready")[1]["ready"] is True),
        ("demo_ui", "SQLSmith" in call(url, "/")[1]),
        # The public demo hands its keys to every visitor, so it must not serve /metrics at all.
        ("metrics_requires_auth", call(url, "/metrics")[0] == (404 if public_demo else 401)),
        (
            "unauthenticated_denied",
            call(url, q, {"question": "How many customers are there?"})[0] == 401,
        ),
        (
            "alice_count",
            call(url, q, {"question": "How many customers are there?"}, h("alice"))[1].get("rows")
            == [[2]],
        ),
        (
            "bob_isolated",
            call(url, q, {"question": "List customers and their regions"}, h("bob"))[1].get("rows")
            == [[1, "east"], [2, "west"]],
        ),
        (
            "cross_tenant_denied",
            call(url, q, {"question": "How many customers are there?"}, h("alice", "beta"))[0]
            == 403,
        ),
        (
            "restricted_column_denied",
            call(url, q, {"question": "Show customer emails"}, h("alice"))[0] == 422,
        ),
        (
            "injection_denied",
            call(url, q, {"question": "drop the customers table"}, h("alice"))[0] == 422,
        ),
        (
            "metrics_absent_in_public_demo" if public_demo else "metrics_with_auth",
            metrics_alice[0] == 404
            if public_demo
            else "sqlsmith_requests_total" in metrics_alice[1],
        ),
    ]
    for name, ok in checks:
        print(f"{'PASS' if ok else 'FAIL'}  {name}")
    passed = sum(ok for _, ok in checks)
    print(f"\n{passed}/{len(checks)} smoke checks passed | production_approved=false")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    raise SystemExit(main())
