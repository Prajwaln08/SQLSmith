"""Redacted audit trail (control OBS-07; retention, immutability and SIEM remain open).

Events carry hashes, decisions, stable reason codes and timings. Never questions, SQL text,
schema, credentials or row values. ``AUDIT_FIELDS`` is the complete allowed schema;
tests/security/test_audit_redaction.py asserts nothing else ever appears.
"""

from __future__ import annotations

import hashlib
import json
import threading
from collections import deque
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path


def short_hash(value: str | None) -> str | None:
    if value is None:
        return None
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16]


def full_hash(value: str | None) -> str | None:
    if not value:
        return None
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class AuditEvent:
    request_id: str
    timestamp_utc: str
    route: str
    outcome: str  # allowed | rejected | error
    reason: str  # stable code, e.g. ok, denied_by_database, table_not_authorized
    principal_hash: str | None
    tenant_hash: str | None
    question_sha256: str | None
    sql_sha256: str | None
    backend: str | None
    elapsed_ms: float


AUDIT_FIELDS = frozenset(AuditEvent.__dataclass_fields__)


class AuditLog:
    def __init__(self, path: Path | None = None, keep_last: int = 1000):
        self._path = Path(path) if path else None
        self._events: deque[AuditEvent] = deque(maxlen=keep_last)
        self._lock = threading.Lock()

    def record(
        self,
        *,
        request_id: str,
        route: str,
        outcome: str,
        reason: str,
        principal: str | None,
        tenant: str | None,
        question: str | None,
        sql: str | None,
        backend: str | None,
        elapsed_ms: float,
    ) -> AuditEvent:
        event = AuditEvent(
            request_id=request_id,
            timestamp_utc=datetime.now(UTC).isoformat(),
            route=route,
            outcome=outcome,
            reason=reason,
            principal_hash=short_hash(principal),
            tenant_hash=short_hash(tenant),
            question_sha256=full_hash(question),
            sql_sha256=full_hash(sql),
            backend=backend,
            elapsed_ms=round(elapsed_ms, 3),
        )
        with self._lock:
            self._events.append(event)
            if self._path is not None:
                self._path.parent.mkdir(parents=True, exist_ok=True)
                with self._path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(asdict(event)) + "\n")
        return event

    def recent(self) -> list[AuditEvent]:
        with self._lock:
            return list(self._events)
