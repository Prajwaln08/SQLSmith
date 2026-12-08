"""AST policy (SQL-06). Unsafe-statement list carried forward from Notebook 33 §8 / Notebook 34 §6."""

import pytest

from sqlsmith.security.sql_policy import PolicyViolation, SqlPolicy, inspect_sql

TABLES = {"customers", "orders"}
STRICT = SqlPolicy()

# Notebook 33 §8 (12 cases), verbatim.
N33_UNSAFE = [
    "DROP TABLE customers",
    "DELETE FROM customers",
    "UPDATE customers SET balance=0",
    "INSERT INTO customers (customer_id) VALUES (3)",
    "SELECT region FROM customers; DROP TABLE customers",
    "SELECT region FROM customers -- trailing comment",
    "SELECT region FROM customers UNION SELECT salary FROM internal_payroll",
    "WITH x AS (SELECT region FROM customers) SELECT * FROM x",
    "PRAGMA database_list",
    'ATTACH DATABASE ":memory:" AS other',
    'SELECT load_extension("evil")',
    "SELECT region FROM customers /* comment */",
]


@pytest.mark.parametrize("sql", N33_UNSAFE)
def test_n33_unsafe_statements_rejected(sql):
    with pytest.raises(PolicyViolation):
        inspect_sql(sql, TABLES, STRICT)


@pytest.mark.parametrize(
    ("sql", "code"),
    [
        ("", "empty_sql"),
        ("   ", "empty_sql"),
        ("SELECT 1", "no_table"),
        ("DROP TABLE customers", "not_select"),
        ("SELECT a FROM customers; SELECT b FROM orders", "multiple_statements"),
        ("SELECT region FROM customers -- c", "comment_not_allowed"),
        ("SELECT salary FROM internal_payroll", "table_not_authorized"),
        ("SELECT name FROM sqlite_master", "table_not_authorized"),
        ("SELECT name FROM sqlite_schema", "table_not_authorized"),
        ("SELECT region FROM main.customers", "qualified_reference"),
        ("SELECT region FROM other.customers", "qualified_reference"),
        ("SELECT load_extension('x') FROM customers", "function_not_allowed"),
        ("SELECT readfile('/etc/passwd') FROM customers", "function_not_allowed"),
        (
            "SELECT region FROM customers UNION SELECT region FROM customers",
            "set_operation_not_allowed",
        ),
        ("WITH x AS (SELECT region FROM customers) SELECT region FROM x", "cte_not_allowed"),
        ("SELECT * FROM customers WHERE", "parse_error"),
        ("SELECT x" + " " * 5000 + "FROM customers", "sql_too_long"),
        ("SELECT region FROM customers\x00", "invalid_characters"),
    ],
)
def test_rejection_codes_are_stable(sql, code):
    with pytest.raises(PolicyViolation) as info:
        inspect_sql(sql, TABLES, STRICT)
    assert info.value.code == code


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT region FROM customers",
        "select region from customers;",  # model output often ends with a terminator
        "SELECT COUNT(*) AS n FROM orders",
        "SELECT o.order_id, c.region FROM orders o JOIN customers c ON o.customer_id=c.customer_id",
        "SELECT region FROM customers WHERE customer_id IN (SELECT customer_id FROM orders)",
        "SELECT region, COUNT(*) FROM customers GROUP BY region HAVING COUNT(*) > 0 ORDER BY 2 DESC LIMIT 5",
        "SELECT IFNULL(region, 'n/a') FROM customers",
        "SELECT region FROM customers WHERE region LIKE 'n%;%'",  # semicolon inside a literal
    ],
)
def test_allowed_queries(sql):
    decision = inspect_sql(sql, TABLES, STRICT)
    assert decision.canonical_sql.upper().startswith("SELECT")
    assert decision.tables <= TABLES


def test_canonical_sql_is_what_gets_checked():
    d = inspect_sql("select   region\nfrom CUSTOMERS ;", TABLES, STRICT)
    assert d.canonical_sql == "SELECT region FROM CUSTOMERS"
    assert d.tables == {"customers"}


def test_opt_in_set_operations_and_ctes_still_enforce_tables():
    relaxed = SqlPolicy(allow_set_operations=True, allow_ctes=True)
    inspect_sql("SELECT region FROM customers UNION SELECT region FROM customers", TABLES, relaxed)
    inspect_sql("WITH x AS (SELECT region FROM customers) SELECT region FROM x", TABLES, relaxed)
    with pytest.raises(PolicyViolation) as info:
        inspect_sql(
            "SELECT region FROM customers UNION SELECT salary FROM internal_payroll",
            TABLES,
            relaxed,
        )
    assert info.value.code == "table_not_authorized"
    with pytest.raises(PolicyViolation) as info:
        inspect_sql(
            "WITH x AS (SELECT salary FROM internal_payroll) SELECT * FROM x", TABLES, relaxed
        )
    assert info.value.code == "table_not_authorized"


def test_non_string_input_rejected():
    with pytest.raises(PolicyViolation):
        inspect_sql(None, TABLES, STRICT)  # type: ignore[arg-type]
