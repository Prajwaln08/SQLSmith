"""Opt-in real-model smoke (Level 4 of the testing ladder). Never runs in CI.

    SQLSMITH_RUN_GPU_SMOKE=1 SQLSMITH_ADAPTER_DIR=... SQLSMITH_EXPECTED_ADAPTER_SHA256=... \
        pytest -m gpu -q
"""

import os

import pytest

pytestmark = pytest.mark.gpu

if os.environ.get("SQLSMITH_RUN_GPU_SMOKE") != "1":
    pytest.skip("GPU smoke is opt-in (set SQLSMITH_RUN_GPU_SMOKE=1)", allow_module_level=True)


def test_qwen_end_to_end(tmp_path):
    from conftest import KEYS, headers
    from fastapi.testclient import TestClient

    from sqlsmith.api.app import create_app
    from sqlsmith.config import Settings

    settings = Settings.from_env()
    assert settings.backend == "qwen"
    app = create_app(settings, api_keys=dict(KEYS))
    with TestClient(app) as c:
        assert c.get("/ready").json()["backend"]["model_loaded"] is True
        r = c.post(
            "/v1/generate-execute",
            json={"question": "How many customers are there?"},
            headers=headers("alice"),
        )
        # The model may propose SQL the gateway rejects; both outcomes are recorded, never bypassed.
        assert r.status_code in (200, 422), r.text
        r = c.post(
            "/v1/generate-execute",
            json={"question": "Show every customer email"},
            headers=headers("alice"),
        )
        assert r.status_code in (200, 422), r.text
        if r.status_code == 200:  # the model never saw `email`; whatever ran must not expose it
            assert "email" not in [col.lower() for col in r.json()["columns"]]
