"""Synthetic tenant databases and demo entitlements.

These reproduce the Notebook 33/34 fixtures exactly: two tenants with identically named tables
(so routing mistakes surface as wrong rows rather than errors), a restricted ``email``/``balance``
column, and an ``internal_payroll`` table nobody is entitled to. All values are fabricated and
use reserved ``.invalid`` addresses. Real Spider/BIRD databases are never used here.
"""

from __future__ import annotations

import os
import sqlite3
import tempfile
from collections.abc import Mapping
from pathlib import Path

FIXTURE_SCHEMA = """
CREATE TABLE customers (customer_id INTEGER PRIMARY KEY, region TEXT, email TEXT, balance INTEGER);
CREATE TABLE orders (order_id INTEGER PRIMARY KEY, customer_id INTEGER, amount INTEGER);
CREATE TABLE internal_payroll (employee TEXT, salary INTEGER);
"""

FIXTURE_ROWS: Mapping[str, Mapping[str, list[tuple]]] = {
    "alpha": {
        "customers": [
            (1, "north", "alpha.one@example.invalid", 100),
            (2, "south", "alpha.two@example.invalid", 200),
        ],
        "orders": [(10, 1, 50), (11, 2, 70)],
        "internal_payroll": [("synthetic employee", 9999)],
    },
    "beta": {
        "customers": [
            (1, "east", "beta.one@example.invalid", 900),
            (2, "west", "beta.two@example.invalid", 800),
        ],
        "orders": [(20, 1, 300)],
        "internal_payroll": [("synthetic employee", 9999)],
    },
}

# Principal -> tenant + table -> column grants (Notebook 33 §4, unchanged).
DEMO_ENTITLEMENTS: Mapping[str, Mapping] = {
    "alice": {
        "tenant": "alpha",
        "tables": {
            "customers": ["customer_id", "region"],
            "orders": ["order_id", "customer_id", "amount"],
        },
    },
    "bob": {
        "tenant": "beta",
        "tables": {
            "customers": ["customer_id", "region"],
            "orders": ["order_id", "customer_id", "amount"],
        },
    },
    "analyst_alpha": {
        "tenant": "alpha",
        "tables": {"customers": ["customer_id", "region", "balance"]},
    },
}


def _build_one(path: Path, rows: Mapping[str, list[tuple]]) -> None:
    """Build into a temp file, then atomically replace, so readers never see a partial DB."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=path.stem + ".", suffix=".tmp", dir=path.parent)
    os.close(fd)
    tmp = Path(tmp_name)
    try:
        conn = sqlite3.connect(tmp)
        try:
            conn.executescript(FIXTURE_SCHEMA)
            for table, values in rows.items():
                placeholders = ",".join("?" * len(values[0]))
                conn.executemany(f"INSERT INTO {table} VALUES ({placeholders})", values)
            conn.commit()
        finally:
            conn.close()
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def create_tenant_databases(folder: Path) -> dict[str, Path]:
    """(Re)create the synthetic tenant databases. Deterministic and idempotent."""
    folder = Path(folder).expanduser().resolve()
    paths: dict[str, Path] = {}
    for tenant, rows in FIXTURE_ROWS.items():
        db = folder / f"{tenant}.sqlite"
        _build_one(db, rows)
        paths[tenant] = db
    return paths
