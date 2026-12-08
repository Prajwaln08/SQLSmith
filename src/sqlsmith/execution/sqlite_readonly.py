"""Read-only SQLite execution with an engine-level authorizer (controls DB-02, RES-03, SCHEMA-05).

This is the second, independent gate. Even if the AST policy were bypassed, SQLite itself refuses:

* any write, DDL, ATTACH, PRAGMA, transaction or unknown action (``set_authorizer`` deny-by-default);
* reading a table or **column** outside the principal's grants. This covers ``*``, aliases,
  predicates, ORDER BY/GROUP BY and subqueries, because SQLite reports every column it reads;
* functions outside a small allowlist (blocks ``load_extension``, ``sqlite_version`` …);
* anything on a connection opened ``mode=ro`` with ``PRAGMA query_only=ON``.

Budgets: a progress-handler deadline, a row cap (results are truncated and flagged), and an
output byte cap. The deadline is advisory (cooperative interrupt). A hard wall-clock limit needs
process isolation, which remains open under RES-03.
"""

from __future__ import annotations

import json
import sqlite3
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

ALLOWED_FUNCTIONS = frozenset(
    {
        "count",
        "sum",
        "avg",
        "min",
        "max",
        "total",
        "abs",
        "round",
        "coalesce",
        "ifnull",
        "nullif",
        "lower",
        "upper",
        "length",
        "substr",
        "substring",
        "trim",
        "ltrim",
        "rtrim",
        "replace",
        "instr",
        "date",
        "time",
        "datetime",
        "julianday",
        "strftime",
        "cast",
        "group_concat",
        "printf",
        "iif",
    }
)

_DENIED_ACTION_NAMES = (
    "SQLITE_INSERT",
    "SQLITE_UPDATE",
    "SQLITE_DELETE",
    "SQLITE_ALTER_TABLE",
    "SQLITE_DROP_TABLE",
    "SQLITE_CREATE_TABLE",
    "SQLITE_ATTACH",
    "SQLITE_DETACH",
    "SQLITE_PRAGMA",
    "SQLITE_REINDEX",
    "SQLITE_ANALYZE",
    "SQLITE_CREATE_VIEW",
    "SQLITE_DROP_VIEW",
    "SQLITE_CREATE_TRIGGER",
    "SQLITE_DROP_TRIGGER",
    "SQLITE_CREATE_INDEX",
    "SQLITE_DROP_INDEX",
    "SQLITE_CREATE_VTABLE",
    "SQLITE_DROP_VTABLE",
    "SQLITE_TRANSACTION",
    "SQLITE_SAVEPOINT",
    "SQLITE_RECURSIVE",
)
DENIED_ACTIONS = frozenset(getattr(sqlite3, n) for n in _DENIED_ACTION_NAMES if hasattr(sqlite3, n))


class ExecutionDenied(RuntimeError):
    """Execution refused or interrupted. ``code`` is stable and safe to return to callers."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class ExecutionLimits:
    max_rows: int = 50
    max_output_bytes: int = 64_000
    deadline_ms: float = 1500.0
    max_sql_chars: int = 4000


@dataclass(frozen=True)
class QueryResult:
    columns: list[str]
    rows: list[list]
    row_count: int
    truncated: bool
    elapsed_ms: float


def _make_authorizer(grants: Mapping[str, frozenset[str]]):
    def authorizer(action, arg1, arg2, db_name, _source):
        if action in DENIED_ACTIONS:
            return sqlite3.SQLITE_DENY
        if action == sqlite3.SQLITE_SELECT:
            return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_READ:
            if db_name not in (None, "main"):
                return sqlite3.SQLITE_DENY
            columns = grants.get((arg1 or "").lower())
            if columns is None:
                return sqlite3.SQLITE_DENY
            column = (arg2 or "").lower()
            # SQLite reports an empty column name for e.g. COUNT(*): table-level read only.
            if column and column not in columns:
                return sqlite3.SQLITE_DENY
            return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_FUNCTION:
            name = (arg2 or arg1 or "").lower()
            return sqlite3.SQLITE_OK if name in ALLOWED_FUNCTIONS else sqlite3.SQLITE_DENY
        return sqlite3.SQLITE_DENY  # unknown actions are never trusted

    return authorizer


def _json_safe(value):
    if isinstance(value, bytes | bytearray | memoryview):
        return f"<{len(bytes(value))} bytes>"
    return value


def execute_readonly(
    db_path: Path,
    sql: str,
    grants: Mapping[str, frozenset[str]],
    limits: ExecutionLimits | None = None,
) -> QueryResult:
    """Run one already-policy-checked SELECT against ``db_path`` under ``grants``."""
    limits = limits or ExecutionLimits()
    if not isinstance(sql, str) or not sql.strip() or len(sql) > limits.max_sql_chars:
        raise ExecutionDenied("sql_too_long", "SQL is empty or exceeds the size policy")
    if limits.deadline_ms <= 0 or limits.max_rows < 1:
        raise ExecutionDenied("invalid_budget", "Execution budget is invalid")
    try:
        path = Path(db_path).resolve(strict=True)
    except OSError as exc:
        raise ExecutionDenied("database_unavailable", "Database is not available") from exc
    if not path.is_file() or path.suffix.lower() not in {".sqlite", ".db"}:
        raise ExecutionDenied("database_unavailable", "Database is not available")

    started = time.monotonic()
    conn = sqlite3.connect(
        f"{path.as_uri()}?mode=ro", uri=True, timeout=0.2, check_same_thread=True
    )
    try:
        conn.execute("PRAGMA query_only=ON")
        for attr, value in (
            ("SQLITE_LIMIT_SQL_LENGTH", limits.max_sql_chars + 512),
            ("SQLITE_LIMIT_LENGTH", 1_000_000),
            ("SQLITE_LIMIT_COLUMN", 200),
            ("SQLITE_LIMIT_EXPR_DEPTH", 64),
            ("SQLITE_LIMIT_COMPOUND_SELECT", 8),
            ("SQLITE_LIMIT_ATTACHED", 0),
        ):
            if hasattr(sqlite3, attr):
                conn.setlimit(getattr(sqlite3, attr), value)
        conn.set_authorizer(_make_authorizer(grants))
        deadline = started + limits.deadline_ms / 1000.0
        conn.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 100)

        try:
            cursor = conn.execute(sql)
            columns = [d[0] for d in (cursor.description or [])]
            fetched = cursor.fetchmany(limits.max_rows + 1)
        except sqlite3.DatabaseError as exc:
            msg = str(exc).lower()
            if "interrupt" in msg:
                raise ExecutionDenied(
                    "deadline_exceeded", "Query exceeded its time budget"
                ) from exc
            if "not authorized" in msg or "prohibited" in msg or "access to" in msg:
                raise ExecutionDenied(
                    "denied_by_database", "Query reads data outside your entitlements"
                ) from exc
            # Never surface raw SQLite messages: they can echo identifiers or values.
            raise ExecutionDenied("execution_error", "Query could not be executed") from exc

        truncated = len(fetched) > limits.max_rows
        rows = [[_json_safe(v) for v in row] for row in fetched[: limits.max_rows]]
        if (
            len(json.dumps({"c": columns, "r": rows}, default=str).encode())
            > limits.max_output_bytes
        ):
            raise ExecutionDenied("output_limit_exceeded", "Result exceeds the output size budget")
        return QueryResult(
            columns=columns,
            rows=rows,
            row_count=len(rows),
            truncated=truncated,
            elapsed_ms=round((time.monotonic() - started) * 1000, 3),
        )
    finally:
        conn.close()
