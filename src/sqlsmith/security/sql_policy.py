"""AST-level SQL policy (control SQL-06). The first of two independent gates.

Model output is untrusted. This module parses it with sqlglot (SQLite dialect) and accepts only a
narrow, read-only subset. It also rejects tables the principal is not entitled to, so denials
are fast and explainable. Column-level enforcement deliberately lives in the *database*
authorizer (execution/sqlite_readonly.py). Aliases, ``*`` expansion and subqueries are resolved
there by SQLite itself, not by a re-implementation that could disagree with it.

The SQL that runs is sqlglot's canonical re-serialization of the tree checked here, so "what was
checked" and "what runs" cannot diverge through parser differentials in comments or whitespace.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass

import sqlglot
from sqlglot import exp
from sqlglot.errors import ParseError, TokenError


class PolicyViolation(ValueError):
    """The SQL was rejected. ``code`` is stable and safe to return to callers."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class SqlPolicy:
    max_sql_chars: int = 4000
    allow_set_operations: bool = False
    """UNION / INTERSECT / EXCEPT. Off by default, matching the N33/N34 frozen gateway."""
    allow_ctes: bool = False
    """WITH clauses. Off by default; recursive CTEs are always denied by the DB authorizer."""


@dataclass(frozen=True)
class PolicyDecision:
    canonical_sql: str
    tables: frozenset[str]


_FORBIDDEN_NODE_NAMES = (
    "Insert",
    "Update",
    "Delete",
    "Drop",
    "Create",
    "Alter",
    "Command",
    "Merge",
    "Attach",
    "Detach",
    "Pragma",
    "Transaction",
    "Commit",
    "Rollback",
    "Into",
    "Copy",
    "Grant",
    "Revoke",
    "Use",
    "Set",
    "Load",
    "Analyze",
    "Vacuum",
)
FORBIDDEN_NODES = tuple(getattr(exp, n) for n in _FORBIDDEN_NODE_NAMES if hasattr(exp, n))

# Functions sqlglot does not model (exp.Anonymous) are only allowed from this list. Known
# functions still have to pass the database authorizer's function allowlist at execution time.
ALLOWED_ANONYMOUS_FUNCTIONS = frozenset({"ifnull", "instr", "printf", "julianday"})

_SET_OPERATIONS = (exp.Union, exp.Intersect, exp.Except)


def _strip_terminator(sql: str) -> str:
    text = sql.strip()
    if text.endswith(";"):
        text = text[:-1].rstrip()
    return text


def inspect_sql(sql: object, allowed_tables: Collection[str], policy: SqlPolicy) -> PolicyDecision:
    """Validate ``sql`` and return its canonical form, or raise :class:`PolicyViolation`."""
    if not isinstance(sql, str) or not sql.strip():
        raise PolicyViolation("empty_sql", "SQL is empty")
    if len(sql) > policy.max_sql_chars:
        raise PolicyViolation("sql_too_long", "SQL exceeds the size policy")
    if "\x00" in sql:
        raise PolicyViolation("invalid_characters", "SQL contains a NUL byte")
    text = _strip_terminator(sql)

    try:
        tokens = sqlglot.tokenize(text, read="sqlite")
    except (TokenError, ParseError) as exc:
        raise PolicyViolation("parse_error", "SQL could not be tokenized") from exc
    if any(tok.comments for tok in tokens):
        raise PolicyViolation("comment_not_allowed", "SQL comments are not allowed")

    try:
        trees = sqlglot.parse(text, read="sqlite", error_level=sqlglot.ErrorLevel.RAISE)
    except (TokenError, ParseError) as exc:
        raise PolicyViolation("parse_error", "SQL could not be parsed") from exc
    trees = [t for t in trees if t is not None]
    if len(trees) != 1:
        raise PolicyViolation("multiple_statements", "Exactly one SQL statement is allowed")
    tree = trees[0]

    if isinstance(tree, _SET_OPERATIONS):
        if not policy.allow_set_operations:
            raise PolicyViolation("set_operation_not_allowed", "UNION/INTERSECT/EXCEPT not allowed")
    elif not isinstance(tree, exp.Select):
        raise PolicyViolation("not_select", "Only SELECT queries are allowed")

    for node in tree.walk():
        if isinstance(node, FORBIDDEN_NODES):
            raise PolicyViolation("forbidden_operation", "Forbidden SQL operation")
        if isinstance(node, _SET_OPERATIONS) and not policy.allow_set_operations:
            raise PolicyViolation("set_operation_not_allowed", "UNION/INTERSECT/EXCEPT not allowed")
        if isinstance(node, exp.Anonymous) and str(node.name).lower() not in (
            ALLOWED_ANONYMOUS_FUNCTIONS
        ):
            raise PolicyViolation("function_not_allowed", "SQL function is not allowed")

    cte_names = {cte.alias_or_name.lower() for cte in tree.find_all(exp.CTE)}
    if cte_names and not policy.allow_ctes:
        raise PolicyViolation("cte_not_allowed", "WITH clauses are not allowed")

    allowed = {t.lower() for t in allowed_tables}
    used: set[str] = set()
    for table in tree.find_all(exp.Table):
        if table.args.get("db") is not None or table.args.get("catalog") is not None:
            raise PolicyViolation(
                "qualified_reference", "Schema- or database-qualified tables are not allowed"
            )
        name = table.name.lower()
        if not name:
            raise PolicyViolation("table_function_not_allowed", "Table-valued expressions denied")
        if name in cte_names:
            continue
        if name not in allowed:
            raise PolicyViolation("table_not_authorized", "Table is not authorized")
        used.add(name)
    if not used:
        raise PolicyViolation("no_table", "At least one authorized table is required")

    canonical = tree.sql(dialect="sqlite")
    if len(canonical) > policy.max_sql_chars:
        raise PolicyViolation("sql_too_long", "Canonical SQL exceeds the size policy")
    return PolicyDecision(canonical_sql=canonical, tables=frozenset(used))
