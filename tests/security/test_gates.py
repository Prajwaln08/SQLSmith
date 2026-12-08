"""Security invariants: configuration gates, audit redaction, no schema-existence oracle."""

import dataclasses
import json
import re
from datetime import datetime

import pytest
from conftest import KEYS, headers, make_settings
from fastapi.testclient import TestClient

from sqlsmith import PRODUCTION_APPROVED
from sqlsmith.api.app import create_app
from sqlsmith.cli import main as cli_main
from sqlsmith.config import ConfigError, Settings
from sqlsmith.observability.audit import AUDIT_FIELDS


# ---- production gate -------------------------------------------------------------------------------
def test_production_is_not_approved():
    assert PRODUCTION_APPROVED is False
    assert Settings().production_approved is False


def test_production_env_refuses_to_start(monkeypatch):
    monkeypatch.setenv("SQLSMITH_ENV", "production")
    with pytest.raises(ConfigError, match="NOT production approved"):
        Settings.from_env()


def test_production_flag_cannot_be_set(monkeypatch):
    monkeypatch.setenv("SQLSMITH_PRODUCTION_APPROVED", "true")
    with pytest.raises(ConfigError):
        Settings.from_env()


@pytest.mark.parametrize(
    "overrides",
    [
        {"env": "staging"},  # no API keys outside demo envs
        {"env": "staging", "api_keys": "alice:" + "x" * 30},  # mock backend not allowed in staging
        {"backend": "qwen"},  # qwen needs a pinned adapter hash
        {"backend": "qwen", "expected_adapter_sha256": "abc"},
        {"env": "nonsense"},
        {"backend": "gpt"},
    ],
)
def test_unsafe_configurations_rejected(overrides):
    with pytest.raises(ConfigError):
        Settings(**overrides).validate()


def test_serve_refuses_non_loopback_without_explicit_opt_in(monkeypatch, capsys):
    monkeypatch.delenv("SQLSMITH_ENABLE_PUBLIC_LISTENER", raising=False)
    assert cli_main(["serve", "--host", "0.0.0.0"]) == 2
    assert "Refusing to bind" in capsys.readouterr().err


def test_demo_ui_disabled_outside_demo_envs(tmp_path):
    settings = dataclasses.replace(
        make_settings(tmp_path), env="colab", api_keys=",".join(f"{s}:{k}" for s, k in KEYS.items())
    )
    app = create_app(settings)
    with TestClient(app) as c:
        assert c.get("/demo/session").status_code == 404
        assert c.get("/").json()["production_approved"] is False


@pytest.mark.parametrize(
    "overrides",
    [
        {"backend": "qwen", "expected_adapter_sha256": "a" * 64},  # never a real model
        {"api_keys": "alice:" + "x" * 30},  # never real credentials
        {"entitlements_file": "configs/entitlements.example.yaml"},  # never custom data
    ],
)
def test_public_demo_env_is_locked_to_synthetic_mock(tmp_path, overrides):
    with pytest.raises(ConfigError, match="public showcase"):
        dataclasses.replace(make_settings(tmp_path), env="demo", **overrides).validate()


def test_public_demo_env_serves_ui_without_metrics(tmp_path):
    app = create_app(dataclasses.replace(make_settings(tmp_path), env="demo"))
    with TestClient(app) as c:
        session = c.get("/demo/session").json()
        assert session["environment"] == "demo" and session["backend"] == "mock"
        key = session["principals"][0]["api_key"]
        assert key.startswith("demo-")
        assert c.get("/metrics", headers={"x-api-key": key}).status_code == 404
        csp = c.get("/").headers["content-security-policy"]
        assert "frame-ancestors https://huggingface.co;" in csp


def _demo_client(tmp_path, burst=2):
    settings = dataclasses.replace(
        make_settings(tmp_path), env="demo", rate_burst=burst, rate_per_second=0.01
    )
    client = TestClient(create_app(settings))
    p = client.get("/demo/session").json()["principals"][0]
    return client, {"X-API-Key": p["api_key"], "X-Tenant-Id": p["tenant"]}


def _ask(client, auth, visitor):
    return client.post(
        "/v1/generate-execute",
        json={"question": "How many customers are there?"},
        headers={**auth, "X-Forwarded-For": f"{visitor}, 10.0.0.1"},
    ).status_code


def test_public_demo_rate_limits_each_visitor_separately(tmp_path):
    client, auth = _demo_client(tmp_path)
    with client:
        assert [_ask(client, auth, "198.51.100.1") for _ in range(3)] == [200, 200, 429]
        # A heavy visitor no longer locks everyone else out of the shared demo user.
        assert _ask(client, auth, "198.51.100.2") == 200


def test_public_demo_keeps_a_shared_backstop_against_spoofed_visitors(tmp_path):
    client, auth = _demo_client(tmp_path, burst=1)
    with client:
        # Faking a new address per request escapes the per-visitor bucket, but the shared
        # per-user budget (5x) still caps the total, as it did before per-visitor limits.
        codes = [_ask(client, auth, f"203.0.113.{i}") for i in range(7)]
        assert codes == [200] * 5 + [429] * 2


def test_visitor_headers_are_ignored_outside_the_public_demo(tmp_path):
    settings = make_settings(tmp_path, rate_burst=2, rate_per_second=0.01)
    with TestClient(create_app(settings, api_keys=dict(KEYS))) as client:
        auth = headers("alice")
        codes = [_ask(client, auth, f"203.0.113.{i}") for i in range(3)]
        assert codes == [200, 200, 429]


def test_local_ui_still_forbids_framing(tmp_path):
    app = create_app(make_settings(tmp_path))
    with TestClient(app) as c:
        assert "frame-ancestors 'none'" in c.get("/").headers["content-security-policy"]


def test_unknown_principal_keys_rejected(tmp_path):
    with pytest.raises(RuntimeError):
        create_app(make_settings(tmp_path), api_keys={"mallory": "m" * 30})


# ---- audit redaction (OBS-07) ------------------------------------------------------------------------
SENSITIVE = [
    "alpha.one@example.invalid",
    "beta.one@example.invalid",
    "synthetic employee",
    "9999",
    "SELECT",
    "DROP TABLE",
    "customers",
    "How many",
    KEYS["alice"],
    KEYS["bob"],
]


def test_audit_events_are_redacted(tmp_path):
    audit_file = tmp_path / "audit.jsonl"
    app = create_app(make_settings(tmp_path, audit_path=audit_file), api_keys=dict(KEYS))
    with TestClient(app) as c:
        for subject in ("alice", "bob", "analyst_alpha"):
            for q in (
                "How many customers are there?",
                "Show customer emails",
                "drop it all",
                "What are the payroll salaries?",
            ):
                c.post("/v1/generate-execute", json={"question": q}, headers=headers(subject))
        c.post("/v1/execute", json={"sql": "SELECT email FROM customers"}, headers=headers("alice"))
        c.post(
            "/v1/execute",
            json={"sql": "SELECT region FROM customers"},
            headers=headers("alice", "beta"),
        )
    events = app.state.gateway.audit.recent()
    assert len(events) == 14
    for event in events:
        assert set(dataclasses.asdict(event)) == AUDIT_FIELDS
    text = audit_file.read_text()
    assert len(text.splitlines()) == 14
    # IDs, digests, timestamps and timings can contain any digit run (e.g. "9999") by chance, so
    # they are checked for shape/type; the text fields must not contain any sensitive marker.
    opaque = {"request_id", "principal_hash", "tenant_hash", "question_sha256", "sql_sha256"}
    for line in text.splitlines():
        record = json.loads(line)
        for field in opaque:
            value = record[field]
            assert value is None or re.fullmatch(r"[0-9a-f]{16,64}", value), (field, value)
        assert isinstance(record["elapsed_ms"], int | float)
        datetime.fromisoformat(record["timestamp_utc"])
        readable = json.dumps({k: record[k] for k in ("route", "outcome", "reason", "backend")})
        for marker in SENSITIVE:
            assert marker not in readable, marker
    reasons = {json.loads(line)["reason"] for line in text.splitlines()}
    # Precise internal reasons are kept for forensics even though the API collapses them.
    assert {
        "ok",
        "denied_by_database",
        "not_select",
        "table_not_authorized",
        "tenant_mismatch",
    } <= reasons
    mismatch = next(json.loads(x) for x in text.splitlines() if '"tenant_mismatch"' in x)
    assert mismatch["principal_hash"] is not None  # who tried is recorded (hashed)


# ---- no schema-existence oracle ---------------------------------------------------------------------
def test_unauthorized_and_nonexistent_references_look_identical(client):
    def probe(sql):
        r = client.post("/v1/execute", json={"sql": sql}, headers=headers("alice"))
        body = r.json()
        return r.status_code, body["error"]["code"], body["error"]["message"]

    exists_but_denied = probe("SELECT email FROM customers")
    does_not_exist = probe("SELECT no_such_column FROM customers")
    assert exists_but_denied == does_not_exist
    assert probe("SELECT x FROM internal_payroll") == probe("SELECT x FROM no_such_table")


def test_serve_refuses_port_already_in_use(capsys):
    import socket

    with socket.socket() as other_service:
        other_service.bind(("127.0.0.1", 0))
        other_service.listen()
        busy = other_service.getsockname()[1]
        assert cli_main(["serve", "--port", str(busy)]) == 2
    err = capsys.readouterr().err
    assert f"Port {busy} is already in use" in err and "sqlsmith serve --port" in err


def test_serve_recognises_an_already_running_sqlsmith(capsys):
    import json as _json
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer

    class FakeSQLSmith(BaseHTTPRequestHandler):
        def do_GET(self):
            body = _json.dumps({"status": "ok", "service": "sqlsmith"}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = HTTPServer(("127.0.0.1", 0), FakeSQLSmith)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        assert cli_main(["serve", "--port", str(port)]) == 2
    finally:
        server.shutdown()
        server.server_close()
    err = capsys.readouterr().err
    assert f"SQLSmith is already running on port {port}" in err
    assert "another service" not in err
