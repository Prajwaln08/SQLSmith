from __future__ import annotations

import warnings
from pathlib import Path

import pytest

warnings.filterwarnings("ignore", message="Using `httpx` with `starlette.testclient`")

from fastapi.testclient import TestClient  # noqa: E402

from sqlsmith.api.app import create_app  # noqa: E402
from sqlsmith.config import Settings  # noqa: E402
from sqlsmith.fixtures import create_tenant_databases  # noqa: E402
from sqlsmith.security.entitlements import EntitlementStore  # noqa: E402

KEYS = {
    "alice": "test-alice-key-0123456789abcdef",
    "bob": "test-bob-key-0123456789abcdefgh",
    "analyst_alpha": "test-analyst-key-0123456789abcd",
}


@pytest.fixture(scope="session")
def databases(tmp_path_factory) -> dict[str, Path]:
    return create_tenant_databases(tmp_path_factory.mktemp("fixtures"))


@pytest.fixture(scope="session")
def store(databases) -> EntitlementStore:
    return EntitlementStore.demo(databases)


def make_settings(tmp_path: Path, **overrides) -> Settings:
    base = dict(
        env="ci",
        backend="mock",
        fixture_dir=tmp_path / "fx",
        rate_burst=1000,
        rate_per_second=1000.0,
        max_concurrency=16,
    )
    base.update(overrides)
    return Settings(**base)


@pytest.fixture()
def app(tmp_path):
    return create_app(make_settings(tmp_path), api_keys=dict(KEYS))


@pytest.fixture()
def client(app):
    with TestClient(app) as c:
        yield c


def headers(subject: str, tenant: str | None = None) -> dict[str, str]:
    tenants = {"alice": "alpha", "bob": "beta", "analyst_alpha": "alpha"}
    return {"X-API-Key": KEYS[subject], "X-Tenant-Id": tenant or tenants[subject]}
