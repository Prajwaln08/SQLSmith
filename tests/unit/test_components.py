"""Identity, guards, entitlements, schema view, prompt contract and mock backend."""

import hashlib

import pytest

from sqlsmith.catalog.entitled_schema import entitled_schema_ddl
from sqlsmith.inference.interfaces import GenerationError, SQLGenerator
from sqlsmith.inference.mock_backend import EXAMPLE_QUESTIONS, MockBackend
from sqlsmith.inference.prompt_builder import (
    MAX_NEW_TOKENS,
    PROMPT_CONTEXT_LIMIT,
    SYSTEM_PROMPT,
    extract_sql,
    make_messages,
)
from sqlsmith.security.entitlements import EntitlementError, EntitlementStore
from sqlsmith.security.guards import CapacityGate, TokenBucket
from sqlsmith.security.identity import (
    ApiKeyAuthenticator,
    IdentityConfigError,
    generate_demo_keys,
    parse_api_keys,
)

# SHA-256 of the system prompt frozen in Notebooks 24/25/27 (verified against notebook 24 source).
FROZEN_SYSTEM_PROMPT_SHA256 = "803339f5438e3518651f0b70642f3db23d3ee4cb782c78b64f3436f81afd9938"


# ---- prompt contract -----------------------------------------------------------------------------
def test_system_prompt_matches_frozen_research_prompt():
    assert hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest() == FROZEN_SYSTEM_PROMPT_SHA256


def test_prompt_shape_matches_n24():
    msgs = make_messages("CREATE TABLE t (a INTEGER);", "How many?", evidence="  hint ")
    assert msgs[0] == {"role": "system", "content": SYSTEM_PROMPT}
    assert (
        msgs[1]["content"]
        == "Schema:\nCREATE TABLE t (a INTEGER);\n\nQuestion: How many?\n\nEvidence: hint"
    )
    assert "Evidence" not in make_messages("s", "q")[1]["content"]
    assert (MAX_NEW_TOKENS, PROMPT_CONTEXT_LIMIT) == (256, 8192)


@pytest.mark.parametrize(
    ("raw", "sql"),
    [
        ("SELECT 1", "SELECT 1"),
        ("```sql\nSELECT a FROM t\n```", "SELECT a FROM t"),
        ("Here you go:\n```\nSELECT a FROM t;\n```\nthanks", "SELECT a FROM t;"),
        ("  SELECT a FROM t  ", "SELECT a FROM t"),
        ("", ""),
    ],
)
def test_extract_sql(raw, sql):
    assert extract_sql(raw) == sql


# ---- mock backend ----------------------------------------------------------------------------------
def test_mock_backend_conforms_and_is_deterministic():
    backend = MockBackend()
    assert isinstance(backend, SQLGenerator) and backend.ready
    for q in EXAMPLE_QUESTIONS:
        assert backend.generate(q, "").sql == backend.generate(q, "").sql
    with pytest.raises(GenerationError) as info:
        backend.generate("what is the meaning of life", "")
    assert info.value.code == "mock_no_match"


# ---- identity ----------------------------------------------------------------------------------------
def test_api_key_authenticator():
    auth = ApiKeyAuthenticator({"alice": "a" * 24, "bob": "b" * 30})
    assert auth.authenticate("a" * 24) == "alice"
    assert auth.authenticate("b" * 30) == "bob"
    for bad in (None, "", "a" * 23, "a" * 25, "A" * 24):
        assert auth.authenticate(bad) is None


@pytest.mark.parametrize("mapping", [{"alice": "short"}, {"a": "x" * 24, "b": "x" * 24}])
def test_api_key_config_errors(mapping):
    with pytest.raises(IdentityConfigError):
        ApiKeyAuthenticator(mapping)


def test_parse_api_keys():
    assert parse_api_keys(" alice:k1 , bob:k2:with:colons ") == {
        "alice": "k1",
        "bob": "k2:with:colons",
    }
    with pytest.raises(IdentityConfigError):
        parse_api_keys("alice")


def test_demo_keys_are_random_and_long_enough():
    a, b = generate_demo_keys(["alice"]), generate_demo_keys(["alice"])
    assert a["alice"] != b["alice"] and len(a["alice"]) >= 24


# ---- guards --------------------------------------------------------------------------------------------
def test_token_bucket_refills_per_identity():
    now = [0.0]
    bucket = TokenBucket(burst=2, per_second=1.0, clock=lambda: now[0])
    assert bucket.allow("a") and bucket.allow("a") and not bucket.allow("a")
    assert bucket.allow("b")  # independent identities
    now[0] = 1.0
    assert bucket.allow("a") and not bucket.allow("a")


def test_token_bucket_bounds_identities_and_forgets_refilled_ones():
    now = [0.0]
    bucket = TokenBucket(burst=2, per_second=1.0, clock=lambda: now[0], max_identities=2)
    assert bucket.allow("a") and bucket.allow("b")
    assert not bucket.allow("c")  # table full and nobody has refilled: refuse new identities
    assert bucket.allow("a")  # known identities keep their own budget
    now[0] = 5.0  # everyone refilled, so they can be forgotten to make room
    assert bucket.allow("c")
    assert len(bucket) <= 2
    with pytest.raises(ValueError):
        TokenBucket(burst=1, per_second=1.0, max_identities=0)


def test_capacity_gate_is_non_blocking():
    gate = CapacityGate(1)
    assert gate.acquire() and not gate.acquire()
    gate.release()
    assert gate.acquire()
    with pytest.raises(ValueError):
        CapacityGate(0)


# ---- entitlements + schema view -------------------------------------------------------------------
def test_entitled_schema_hides_restricted_columns_and_tables(store):
    alice = store.principal("alice")
    ddl = entitled_schema_ddl(store.database_for(alice), alice)
    assert "customers (customer_id INTEGER PRIMARY KEY, region TEXT)" in ddl
    assert "orders" in ddl
    for hidden in ("email", "balance", "internal_payroll", "salary"):
        assert hidden not in ddl
    analyst = store.principal("analyst_alpha")
    ddl = entitled_schema_ddl(store.database_for(analyst), analyst)
    assert "balance" in ddl and "orders" not in ddl


def test_entitlement_store_validation(databases):
    with pytest.raises(EntitlementError):
        EntitlementStore.from_mapping({"x": {"tenant": "nope", "tables": {"t": ["a"]}}}, databases)
    with pytest.raises(EntitlementError):
        EntitlementStore.from_mapping({"x": {"tenant": "alpha", "tables": {"t": []}}}, databases)
    with pytest.raises(EntitlementError):
        EntitlementStore.from_mapping({"x": {"tables": {}}}, databases)


def test_entitlements_load_from_yaml(tmp_path, databases):
    f = tmp_path / "e.yaml"
    f.write_text("principals:\n  carol:\n    tenant: beta\n    tables:\n      Orders: [Amount]\n")
    store = EntitlementStore.from_yaml(f, databases)
    carol = store.principal("carol")
    assert carol.can_read_column("orders", "amount") and not carol.can_read_table("customers")


def test_example_entitlements_file_loads(databases):
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "configs/entitlements.example.yaml"
    store = EntitlementStore.from_yaml(path, databases)
    assert set(store.principals) == {"alice", "bob", "analyst_alpha", "finance_beta"}
