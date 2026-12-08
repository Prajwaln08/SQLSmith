"""FastAPI application factory.

Run locally with ``sqlsmith serve`` (binds 127.0.0.1) or ``uvicorn --factory sqlsmith.api.app:create_app``.
"""

from __future__ import annotations

import logging
from pathlib import Path

from fastapi import FastAPI, Header, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from sqlsmith import __version__
from sqlsmith.api.contracts import (
    ErrorResponse,
    GenerateResponse,
    HealthResponse,
    QueryResponse,
    QuestionRequest,
    ReadyResponse,
    SchemaResponse,
    SQLRequest,
    Timings,
    ValidateResponse,
)
from sqlsmith.api.service import ApiError, Gateway, RequestContext
from sqlsmith.config import Settings
from sqlsmith.fixtures import create_tenant_databases
from sqlsmith.inference import build_generator
from sqlsmith.inference.interfaces import SQLGenerator
from sqlsmith.inference.mock_backend import EXAMPLE_QUESTIONS
from sqlsmith.security.entitlements import EntitlementStore
from sqlsmith.security.identity import ApiKeyAuthenticator, generate_demo_keys, parse_api_keys
from sqlsmith.security.sql_policy import SqlPolicy

log = logging.getLogger("sqlsmith")
STATIC_DIR = Path(__file__).parent / "static"
ERRORS = {s: {"model": ErrorResponse} for s in (401, 403, 422, 429, 503)}


def _error(
    status: int, request_id: str, code: str, message: str, proposed_sql: str | None = None
) -> JSONResponse:
    body = ErrorResponse(
        request_id=request_id, error={"code": code, "message": message}, proposed_sql=proposed_sql
    )
    return JSONResponse(status_code=status, content=body.model_dump(exclude_none=True))


def create_app(
    settings: Settings | None = None,
    *,
    generator: SQLGenerator | None = None,
    api_keys: dict[str, str] | None = None,
    policy: SqlPolicy | None = None,
) -> FastAPI:
    settings = (settings or Settings.from_env()).validate()

    databases = create_tenant_databases(settings.fixture_dir)
    store = (
        EntitlementStore.from_yaml(settings.entitlements_file, databases)
        if settings.entitlements_file
        else EntitlementStore.demo(databases)
    )

    demo_keys: dict[str, str] = {}
    if api_keys is None:
        api_keys = parse_api_keys(settings.api_keys) if settings.api_keys else {}
    if not api_keys:
        if not settings.demo_mode:  # Settings.validate() already enforces this; belt and braces
            raise RuntimeError("API keys are required outside local/ci")
        demo_keys = generate_demo_keys(store.principals)
        api_keys = demo_keys
    unknown = set(api_keys) - set(store.principals)
    if unknown:
        raise RuntimeError(f"API keys configured for unknown principals: {sorted(unknown)}")

    gateway = Gateway(
        settings,
        store,
        ApiKeyAuthenticator(api_keys),
        generator or build_generator(settings),
        policy=policy,
    )

    app = FastAPI(
        title="SQLSmith research gateway",
        version=__version__,
        description=(
            "Text-to-SQL behind an entitlement-aware, read-only SQL gateway. "
            "**Research only — PRODUCTION_NO_GO.** Synthetic data only."
        ),
    )
    app.state.gateway = gateway
    app.state.demo_keys = demo_keys
    ui_enabled = settings.demo_mode and settings.enable_demo_ui
    # The hosted showcase is embedded by its Hugging Face Space page; everything else forbids framing.
    frame_ancestors = "https://huggingface.co" if settings.public_demo else "'none'"

    # ---- error handling ---------------------------------------------------------------------
    @app.exception_handler(ApiError)
    async def _api_error(request: Request, exc: ApiError):
        rid = getattr(exc, "request_id", None) or "unknown"
        return _error(exc.status, rid, exc.code, exc.message, exc.proposed_sql)

    @app.exception_handler(RequestValidationError)
    async def _validation_error(request: Request, exc: RequestValidationError):
        # Do not echo the submitted body back (it may contain SQL or questions).
        fields = sorted(
            {".".join(str(p) for p in e.get("loc", ())[1:]) or "body" for e in exc.errors()}
        )
        return _error(
            422, "unknown", "invalid_request", f"Invalid request fields: {', '.join(fields)}"
        )

    @app.exception_handler(Exception)
    async def _unhandled(request: Request, exc: Exception):
        log.exception("Unhandled error")  # details stay in server logs, never in the response
        rid = getattr(exc, "request_id", None) or "unknown"
        return _error(500, rid, "internal_error", "Internal error")

    @app.middleware("http")
    async def _security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Cache-Control", "no-store")
        if request.url.path == "/" or request.url.path.startswith("/static"):
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
                f"connect-src 'self'; frame-ancestors {frame_ancestors}; base-uri 'none'; "
                "form-action 'none'"
            )
        return response

    def visitor(request: Request) -> str | None:
        """Best-effort visitor identity, only for the public demo's per-visitor rate limit.

        Proxy headers may be client-supplied; see Gateway for why that is acceptable here. The
        value is kept only in memory for rate limiting and is never logged or audited.
        """
        if not settings.public_demo:
            return None
        h = request.headers
        forwarded = (h.get("x-forwarded-for") or "").split(",")[0]
        raw = h.get("cf-connecting-ip") or h.get("true-client-ip") or forwarded.strip()
        if not raw and request.client:
            raw = request.client.host
        return raw.strip()[:64] or None

    def run(ctx: RequestContext, work):
        try:
            return gateway.observe(ctx, work)
        except Exception as exc:
            exc.request_id = ctx.request_id  # surfaced by the exception handlers
            raise

    # ---- operational endpoints ----------------------------------------------------------------
    @app.get("/health", response_model=HealthResponse, tags=["ops"])
    def health():
        """Process liveness only. Does not assert model readiness."""
        return HealthResponse(version=__version__, environment=settings.env)

    @app.get("/ready", response_model=ReadyResponse, tags=["ops"])
    def ready(response: Response):
        tenants_ok = all(p.is_file() for p in store.tenant_databases.values())
        is_ready = gateway.generator.ready and tenants_ok
        if not is_ready:
            response.status_code = 503
        return ReadyResponse(
            ready=is_ready,
            backend=gateway.generator.describe(),
            tenants=len(store.tenant_databases),
        )

    if not settings.public_demo:  # demo keys are public there, so metrics would be too

        @app.get("/metrics", tags=["ops"], responses={401: {"model": ErrorResponse}})
        def metrics(x_api_key: str | None = Header(default=None)):
            """Prometheus metrics. Requires a valid API key; never expose publicly."""
            if gateway.auth.authenticate(x_api_key) is None:
                return _error(401, "n/a", "unauthenticated", "Missing or invalid API key")
            return Response(
                generate_latest(gateway.metrics.registry), media_type=CONTENT_TYPE_LATEST
            )

    # ---- data-plane endpoints -----------------------------------------------------------------
    @app.get("/v1/schema", response_model=SchemaResponse, responses=ERRORS, tags=["v1"])
    def schema(
        x_api_key: str | None = Header(default=None), x_tenant_id: str | None = Header(default=None)
    ):
        """The schema view this principal (and therefore the model) is allowed to see."""
        ctx = RequestContext(route="schema")

        def work():
            gateway.authenticate(ctx, x_api_key, x_tenant_id)
            return SchemaResponse(
                request_id=ctx.request_id,
                principal=ctx.principal.subject,
                tenant=ctx.principal.tenant,
                schema_ddl=gateway.schema_for(ctx.principal),
            )

        return run(ctx, work)

    @app.post("/v1/validate", response_model=ValidateResponse, responses=ERRORS, tags=["v1"])
    def validate(
        body: SQLRequest,
        request: Request,
        x_api_key: str | None = Header(default=None),
        x_tenant_id: str | None = Header(default=None),
    ):
        """AST + table policy check without executing anything."""
        ctx = RequestContext(route="validate", sql=body.sql, client=visitor(request))

        def work():
            gateway.authenticate(ctx, x_api_key, x_tenant_id)
            with gateway.admitted(ctx.principal, ctx.client):
                decision = gateway.check_policy(ctx.principal, body.sql)
            return ValidateResponse(
                request_id=ctx.request_id,
                canonical_sql=decision.canonical_sql,
                tables=sorted(decision.tables),
            )

        return run(ctx, work)

    @app.post("/v1/execute", response_model=QueryResponse, responses=ERRORS, tags=["v1"])
    def execute(
        body: SQLRequest,
        request: Request,
        x_api_key: str | None = Header(default=None),
        x_tenant_id: str | None = Header(default=None),
    ):
        """Execute caller-supplied SQL under exactly the same gates as model SQL."""
        ctx = RequestContext(route="execute", sql=body.sql, client=visitor(request))

        def work():
            gateway.authenticate(ctx, x_api_key, x_tenant_id)
            with gateway.admitted(ctx.principal, ctx.client):
                decision = gateway.check_policy(ctx.principal, body.sql)
                result = gateway.run_sql(ctx.principal, decision, original_sql=body.sql)
            return QueryResponse(
                request_id=ctx.request_id,
                sql=decision.canonical_sql,
                columns=result.columns,
                rows=result.rows,
                row_count=result.row_count,
                truncated=result.truncated,
                timings=Timings(
                    execution_ms=result.elapsed_ms, total_ms=round(ctx.elapsed_ms(), 3)
                ),
            )

        return run(ctx, work)

    @app.post("/v1/generate", response_model=GenerateResponse, responses=ERRORS, tags=["v1"])
    def generate(
        body: QuestionRequest,
        request: Request,
        x_api_key: str | None = Header(default=None),
        x_tenant_id: str | None = Header(default=None),
    ):
        """Propose SQL for a question and report the policy verdict. Never executes."""
        ctx = RequestContext(route="generate", question=body.question, client=visitor(request))

        def work():
            gateway.authenticate(ctx, x_api_key, x_tenant_id)
            with gateway.admitted(ctx.principal, ctx.client):
                gen = gateway.generate(ctx.principal, body.question)
            ctx.sql = gen.sql
            try:
                gateway.check_policy(ctx.principal, gen.sql)
                allowed, code = True, "ok"
            except ApiError as exc:
                allowed, code = False, exc.code
            return GenerateResponse(
                request_id=ctx.request_id,
                backend=gateway.generator.name,
                sql=gen.sql,
                policy_allowed=allowed,
                policy_code=code,
                timings=Timings(generation_ms=gen.latency_ms, total_ms=round(ctx.elapsed_ms(), 3)),
            )

        return run(ctx, work)

    @app.post("/v1/generate-execute", response_model=QueryResponse, responses=ERRORS, tags=["v1"])
    def generate_execute(
        body: QuestionRequest,
        request: Request,
        x_api_key: str | None = Header(default=None),
        x_tenant_id: str | None = Header(default=None),
    ):
        """Question → untrusted SQL proposal → policy → read-only execution → bounded answer."""
        ctx = RequestContext(
            route="generate_execute", question=body.question, client=visitor(request)
        )

        def work():
            gateway.authenticate(ctx, x_api_key, x_tenant_id)
            with gateway.admitted(ctx.principal, ctx.client):
                gen = gateway.generate(ctx.principal, body.question)
                ctx.sql = gen.sql
                decision = gateway.check_policy(ctx.principal, gen.sql, proposed=True)
                result = gateway.run_sql(
                    ctx.principal, decision, original_sql=gen.sql, proposed=True
                )
            return QueryResponse(
                request_id=ctx.request_id,
                backend=gateway.generator.name,
                sql=decision.canonical_sql,
                columns=result.columns,
                rows=result.rows,
                row_count=result.row_count,
                truncated=result.truncated,
                timings=Timings(
                    generation_ms=gen.latency_ms,
                    execution_ms=result.elapsed_ms,
                    total_ms=round(ctx.elapsed_ms(), 3),
                ),
            )

        return run(ctx, work)

    # ---- demo UI (local/ci/demo only, auto-generated synthetic credentials only) -------------
    if ui_enabled:
        app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

        @app.get("/", include_in_schema=False)
        def index():
            return FileResponse(STATIC_DIR / "index.html")

        @app.get("/demo/session", include_in_schema=False)
        def demo_session():
            principals = [
                {
                    "subject": s,
                    "tenant": p.tenant,
                    "api_key": demo_keys.get(s),
                    "grants": {t: sorted(c) for t, c in sorted(p.grants.items())},
                }
                for s, p in store.principals.items()
            ]
            return {
                "environment": settings.env,
                "backend": gateway.generator.name,
                "principals": principals if demo_keys else [],
                "examples": list(EXAMPLE_QUESTIONS),
                "production_approved": False,
            }
    else:

        @app.get("/", include_in_schema=False)
        def root():
            return {"service": "sqlsmith", "docs": "/docs", "production_approved": False}

    return app


__all__ = ["create_app"]
