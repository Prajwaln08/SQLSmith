"""Render the schema a principal is allowed to see (control SCHEMA-05: metadata minimization).

The model prompt contains only entitled tables and columns. Restricted columns (e.g. ``email``)
and tables (e.g. ``internal_payroll``) are invisible to the model, so it cannot be steered into
naming them by the schema itself. The DB authorizer still blocks them if it tries anyway.

Introspection runs server-side on a trusted read-only connection, never through caller SQL.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from sqlsmith.security.entitlements import Principal


def _quote(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


def entitled_schema_ddl(db_path: Path, principal: Principal) -> str:
    conn = sqlite3.connect(f"{Path(db_path).resolve(strict=True).as_uri()}?mode=ro", uri=True)
    try:
        conn.execute("PRAGMA query_only=ON")
        statements: list[str] = []
        for table in sorted(principal.grants):
            info = conn.execute(f"PRAGMA table_info({_quote(table)})").fetchall()
            if not info:
                continue  # granted table missing from this tenant DB: show nothing
            allowed = principal.grants[table]
            cols = []
            for _cid, name, col_type, _notnull, _default, pk in info:
                if name.lower() not in allowed:
                    continue
                spec = f"{name} {col_type or ''}".rstrip()
                if pk:
                    spec += " PRIMARY KEY"
                cols.append(spec)
            if cols:
                statements.append(f"CREATE TABLE {table} ({', '.join(cols)});")
        return "\n".join(statements)
    finally:
        conn.close()
