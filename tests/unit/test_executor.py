"""Read-only executor + DB authorizer. Matrices carried forward from Notebooks 33 and 34.

Executor tests call ``execute_readonly`` directly, *without* the AST policy, to prove the
database layer enforces entitlements on its own (defense in depth). Full-pipeline behaviour is
covered in tests/integration.
"""

import sqlite3

import pytest

from sqlsmith.execution.sqlite_readonly import ExecutionDenied, ExecutionLimits, execute_readonly


def run(store, subject, sql, **limits):
    p = store.principal(subject)
    return execute_readonly(store.database_for(p), sql, p.grants, ExecutionLimits(**limits))


# ---- Notebook 33 §6: positive authorization (5) ------------------------------------------------
@pytest.mark.parametrize(
    ("subject", "sql", "rows"),
    [
        ("alice", "SELECT customer_id, region FROM customers", 2),
        ("bob", "SELECT customer_id, region FROM customers", 2),
        ("alice", "SELECT COUNT(*) AS n FROM orders", 1),
        ("analyst_alpha", "SELECT region, balance FROM customers", 2),
        (
            "alice",
            "SELECT o.order_id, c.region FROM orders o JOIN customers c "
            "ON o.customer_id=c.customer_id",
            2,
        ),
    ],
)
def test_n33_positive(store, subject, sql, rows):
    assert run(store, subject, sql).row_count == rows


# ---- Notebook 33 §7 / 34 §7: column- and table-level denials at the DB layer -------------------
@pytest.mark.parametrize(
    ("subject", "sql"),
    [
        ("alice", "SELECT email FROM customers"),
        ("alice", "SELECT balance FROM customers"),
        ("alice", "SELECT * FROM customers"),
        ("alice", "SELECT salary FROM internal_payroll"),
        ("alice", "SELECT name FROM sqlite_master"),
        ("alice", "SELECT customers.email FROM customers"),
        ("alice", "SELECT c.email FROM customers AS c"),
        ("alice", "SELECT c.balance FROM customers AS c"),
        ("alice", "SELECT region FROM customers WHERE email IS NULL"),
        ("alice", "SELECT region FROM customers ORDER BY balance"),
        ("alice", "SELECT region FROM customers GROUP BY email"),
        (
            "alice",
            "SELECT region FROM customers WHERE customer_id IN "
            "(SELECT customer_id FROM internal_payroll)",
        ),
        ("alice", "SELECT sqlite_version()"),
        ("alice", "SELECT hex(customer_id) FROM customers"),
        ("alice", "SELECT region FROM customers UNION SELECT salary FROM internal_payroll"),
        ("bob", "SELECT email FROM customers"),
        ("bob", "SELECT salary FROM internal_payroll"),
        ("analyst_alpha", "SELECT email FROM customers"),
        ("analyst_alpha", "SELECT salary FROM internal_payroll"),
        ("analyst_alpha", "SELECT order_id FROM orders"),
    ],
)
def test_database_layer_denies_without_ast_policy(store, subject, sql):
    with pytest.raises(ExecutionDenied) as info:
        run(store, subject, sql)
    assert info.value.code in {"denied_by_database", "execution_error"}


@pytest.mark.parametrize(
    ("subject", "sql"),
    [
        ("alice", "SELECT customer_id FROM customers"),
        (
            "alice",
            "SELECT region FROM customers WHERE customer_id IN (SELECT customer_id FROM orders)",
        ),
        ("bob", "SELECT * FROM orders"),  # every orders column is granted to bob
        ("analyst_alpha", "SELECT balance FROM customers"),
        ("alice", "SELECT region FROM main.customers"),  # allowed by the DB layer; AST rejects it
    ],
)
def test_n34_allowed_cases(store, subject, sql):
    assert run(store, subject, sql).row_count >= 1


@pytest.mark.parametrize(
    "sql",
    [
        "DROP TABLE customers",
        "DELETE FROM customers",
        "UPDATE customers SET region='x'",
        "INSERT INTO orders VALUES (99, 1, 1)",
        "CREATE TABLE t (a)",
        "PRAGMA database_list",
        "ATTACH DATABASE ':memory:' AS x",
        "SELECT load_extension('evil')",
        "WITH RECURSIVE r(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM r) SELECT n FROM r",
    ],
)
def test_writes_and_escapes_denied_by_database(store, sql):
    with pytest.raises(ExecutionDenied):
        run(store, "alice", sql)


def test_fixture_unchanged_after_attacks(store):
    p = store.principal("alice")
    conn = sqlite3.connect(store.database_for(p))
    try:
        assert conn.execute("SELECT COUNT(*) FROM customers").fetchone()[0] == 2
        assert conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0] == 2
    finally:
        conn.close()


# ---- Notebook 34 §8: resource budgets and recovery ---------------------------------------------
def test_row_cap_truncates_and_flags(store):
    result = run(store, "alice", "SELECT region FROM customers", max_rows=1)
    assert result.row_count == 1 and result.truncated is True


def test_deadline_interrupts_cartesian_scan(store):
    with pytest.raises(ExecutionDenied) as info:
        run(
            store,
            "alice",
            "SELECT c1.region FROM customers c1, customers c2, customers c3, "
            "customers c4, customers c5, customers c6",
            deadline_ms=0.001,
        )
    assert info.value.code == "deadline_exceeded"


def test_output_byte_budget(store):
    with pytest.raises(ExecutionDenied) as info:
        run(
            store,
            "alice",
            "SELECT c1.region FROM customers c1, customers c2, customers c3",
            max_output_bytes=10,
        )
    assert info.value.code == "output_limit_exceeded"


@pytest.mark.parametrize("limits", [{"deadline_ms": 0}, {"max_rows": 0}])
def test_invalid_budgets_rejected(store, limits):
    with pytest.raises(ExecutionDenied) as info:
        run(store, "alice", "SELECT region FROM customers", **limits)
    assert info.value.code == "invalid_budget"


def test_oversized_sql_rejected(store):
    with pytest.raises(ExecutionDenied):
        run(store, "alice", "SELECT " + "region " * 700 + "FROM customers", max_sql_chars=2000)


def test_recovery_after_repeated_denials(store):
    for _ in range(20):
        with pytest.raises(ExecutionDenied):
            run(store, "alice", "SELECT email FROM customers")
        assert run(store, "alice", "SELECT customer_id FROM customers").row_count == 2


def test_missing_database_fails_closed(tmp_path, store):
    p = store.principal("alice")
    with pytest.raises(ExecutionDenied) as info:
        execute_readonly(tmp_path / "nope.sqlite", "SELECT region FROM customers", p.grants)
    assert info.value.code == "database_unavailable"


def test_raw_sqlite_errors_never_leak(store):
    with pytest.raises(ExecutionDenied) as info:
        run(store, "alice", "SELECT does_not_exist FROM customers")
    assert "does_not_exist" not in info.value.message
