"""The gateway pipeline, independent of HTTP:

    authenticate → bind tenant → rate limit → admit → entitled schema → generate (untrusted)
    → AST policy → read-only execution under the DB authorizer → bounded result + redacted audit

Every failure maps to a stable public error code. Internal detail goes to the audit log only.
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass, field

from sqlsmith.catalog.entitled_schema import entitled_schema_ddl
from sqlsmith.config import Settings
from sqlsmith.execution.sqlite_readonly import (
    ExecutionDenied,
    ExecutionLimits,
    QueryResult,
    execute_readonly,
)
from sqlsmith.inference.interfaces import Generation, GenerationError, SQLGenerator
from sqlsmith.observability.audit import AuditLog
from sqlsmith.observability.metrics import Metrics
from sqlsmith.security.entitlements import EntitlementStore, Principal
from sqlsmith.security.guards import CapacityGate, TokenBucket
from sqlsmith.security.identity import ApiKeyAuthenticator
from sqlsmith.security.sql_policy import PolicyDecision, PolicyViolation, SqlPolicy, inspect_sql

# Execution failures that could reveal whether a column/table *exists* are collapsed into one
# public code, so the API is not a schema-probing oracle. The audit keeps the precise reason.
_COLLAPSED_EXECUTION_CODES = {"denied_by_database", "execution_error"}


class ApiError(Exception):
    def __init__(
        self,
        status: int,
        code: str,
        message: str,
        *,
        internal_reason: str | None = None,
        proposed_sql: str | None = None,
    ):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.internal_reason = internal_reason or code
        self.proposed_sql = proposed_sql


MAX_DEMO_VISITORS = 10_000
DEMO_SHARED_MULTIPLIER = 5


@dataclass
class RequestContext:
    route: str
    request_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    started: float = field(default_factory=time.perf_counter)
    principal: Principal | None = None
    client: str | None = None  # visitor identity; used only for public-demo rate limiting
    question: str | None = None
    sql: str | None = None

    def elapsed_ms(self) -> float:
        return (time.perf_counter() - self.started) * 1000


class Gateway:
    def __init__(
        self,
        settings: Settings,
        store: EntitlementStore,
        auth: ApiKeyAuthenticator,
        generator: SQLGenerator,
        policy: SqlPolicy | None = None,
        audit: AuditLog | None = None,
    ):
        self.settings = settings
        self.store = store
        self.auth = auth
        self.generator = generator
        self.policy = policy or SqlPolicy()
        self.limits = ExecutionLimits(
            max_rows=settings.max_rows,
            max_output_bytes=settings.max_output_bytes,
            deadline_ms=settings.query_deadline_ms,
            max_sql_chars=self.policy.max_sql_chars,
        )
        if settings.public_demo:
            # Visitors share the demo principals, so each visitor gets the normal budget and the
            # shared per-principal bucket becomes a larger backstop. Visitor identities come from
            # proxy headers that may be spoofable; spoofing only escapes the per-visitor bucket and
            # still hits the shared backstop, so it is never weaker than one bucket per principal.
            self.visitor_bucket: TokenBucket | None = TokenBucket(
                settings.rate_burst, settings.rate_per_second, max_identities=MAX_DEMO_VISITORS
            )
            self.bucket = TokenBucket(
                settings.rate_burst * DEMO_SHARED_MULTIPLIER,
                settings.rate_per_second * DEMO_SHARED_MULTIPLIER,
            )
        else:
            self.visitor_bucket = None
            self.bucket = TokenBucket(settings.rate_burst, settings.rate_per_second)
        self.gate = CapacityGate(settings.max_concurrency)
        self.audit = audit or AuditLog(settings.audit_path)
        self.metrics = Metrics()

    # ---- identity ---------------------------------------------------------------------------
    def authenticate(
        self, ctx: RequestContext, api_key: str | None, tenant_header: str | None
    ) -> Principal:
        subject = self.auth.authenticate(api_key)
        principal = self.store.principal(subject) if subject else None
        if principal is None:
            raise ApiError(401, "unauthenticated", "Missing or invalid API key")
        ctx.principal = principal  # audit who tried, even if the tenant claim is wrong
        if tenant_header != principal.tenant:
            # The caller's tenant claim is checked, never trusted (IAM-01).
            raise ApiError(
                403, "tenant_mismatch", "Tenant does not match the authenticated principal"
            )
        return principal

    @contextmanager
    def admitted(self, principal: Principal, client: str | None = None):
        if self.visitor_bucket is not None and not self.visitor_bucket.allow(client or "unknown"):
            raise ApiError(429, "rate_limited", "Request budget exceeded; retry later")
        if not self.bucket.allow(principal.subject):
            raise ApiError(429, "rate_limited", "Request budget exceeded; retry later")
        if not self.gate.acquire():
            raise ApiError(503, "capacity_exceeded", "Service is at capacity; retry later")
        try:
            yield
        finally:
            self.gate.release()

    # ---- pipeline steps --------------------------------------------------------------------
    def schema_for(self, principal: Principal) -> str:
        return entitled_schema_ddl(self.store.database_for(principal), principal)

    def check_policy(
        self, principal: Principal, sql: str, *, proposed: bool = False
    ) -> PolicyDecision:
        try:
            return inspect_sql(sql, principal.grants.keys(), self.policy)
        except PolicyViolation as exc:
            raise ApiError(
                422, exc.code, exc.message, proposed_sql=sql if proposed else None
            ) from exc

    def run_sql(
        self,
        principal: Principal,
        decision: PolicyDecision,
        *,
        original_sql: str,
        proposed: bool = False,
    ) -> QueryResult:
        try:
            return execute_readonly(
                self.store.database_for(principal),
                decision.canonical_sql,
                principal.grants,
                self.limits,
            )
        except ExecutionDenied as exc:
            public = "query_rejected" if exc.code in _COLLAPSED_EXECUTION_CODES else exc.code
            message = (
                "Query was rejected by the database gateway (unauthorized or invalid reference)"
                if public == "query_rejected"
                else exc.message
            )
            raise ApiError(
                422,
                public,
                message,
                internal_reason=exc.code,
                proposed_sql=original_sql if proposed else None,
            ) from exc

    def generate(self, principal: Principal, question: str) -> Generation:
        if not self.generator.ready:
            raise ApiError(503, "backend_not_ready", "Model backend is not ready")
        schema = self.schema_for(principal)
        try:
            generation = self.generator.generate(question, schema)
        except GenerationError as exc:
            raise ApiError(422, exc.code, exc.message) from exc
        self.metrics.generation.labels(self.generator.name).observe(generation.latency_ms / 1000)
        return generation

    # ---- audit wrapper -----------------------------------------------------------------------
    def observe(self, ctx: RequestContext, fn: Callable[[], object]):
        reason, outcome = "ok", "allowed"
        try:
            return fn()
        except ApiError as exc:
            reason, outcome = exc.internal_reason, "rejected"
            raise
        except Exception:
            reason, outcome = "internal_error", "error"
            raise
        finally:
            elapsed = ctx.elapsed_ms()
            self.metrics.requests.labels(ctx.route, reason).inc()
            self.metrics.latency.labels(ctx.route).observe(elapsed / 1000)
            self.audit.record(
                request_id=ctx.request_id,
                route=ctx.route,
                outcome=outcome,
                reason=reason,
                principal=ctx.principal.subject if ctx.principal else None,
                tenant=ctx.principal.tenant if ctx.principal else None,
                question=ctx.question,
                sql=ctx.sql,
                backend=self.generator.name,
                elapsed_ms=elapsed,
            )
