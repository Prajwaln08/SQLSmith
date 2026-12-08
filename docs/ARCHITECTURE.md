# Architecture

SQLSmith turns a natural-language question into SQL with a small open-weight model, then runs
that SQL only if it passes **two independent gates**. The model is treated as an untrusted
SQL author. It is never the permission system.

> Status: research system, **PRODUCTION_NO_GO**. See [SECURITY_MODEL.md](SECURITY_MODEL.md).

## Request lifecycle

```mermaid
sequenceDiagram
    autonumber
    participant C as Caller
    participant API as FastAPI (api/app.py)
    participant GW as Gateway (api/service.py)
    participant CAT as Entitled schema (catalog/)
    participant M as SQL generator (mock | qwen)
    participant P as Gate 1: AST policy (security/sql_policy.py)
    participant DB as Gate 2: read-only SQLite + authorizer (execution/)
    participant A as Audit + metrics (observability/)

    C->>API: POST /v1/generate-execute {question}<br/>X-API-Key, X-Tenant-Id
    API->>GW: authenticate key → principal
    GW-->>API: 401 unauthenticated / 403 tenant_mismatch
    GW->>GW: token bucket (429) + capacity gate (503)
    GW->>CAT: DDL of entitled tables/columns only
    CAT->>M: prompt = frozen system prompt + entitled schema + question
    M-->>GW: proposed SQL (untrusted)
    GW->>P: one SELECT? forbidden nodes? entitled tables?
    P-->>GW: canonical SQL or 422 <policy code>
    GW->>DB: execute canonical SQL (mode=ro, query_only, authorizer, budgets)
    DB-->>GW: rows (capped) or 422 query_rejected / deadline_exceeded / …
    GW->>A: redacted event (hashes + reason code) and Prometheus counters
    GW-->>C: QueryResponse or ErrorResponse (with proposed_sql on generation routes)
```

## The two gates

| | Gate 1: AST policy | Gate 2: database authorizer |
|---|---|---|
| Module | `src/sqlsmith/security/sql_policy.py` | `src/sqlsmith/execution/sqlite_readonly.py` |
| Engine | sqlglot, SQLite dialect | SQLite itself (`sqlite3.set_authorizer`) |
| Enforces | exactly one statement; root is `SELECT` (set operations and CTEs off by default); no comments, NUL bytes, write/DDL/PRAGMA/ATTACH/transaction nodes; unknown (`Anonymous`) functions only from a small allowlist; no schema/database-qualified tables; every physical table in the principal's grant | connection opened `?mode=ro` + `PRAGMA query_only=ON`; deny-by-default on every authorizer action; `SQLITE_READ` allowed only for granted **table and column** (covers `*`, aliases, predicates, ORDER/GROUP BY, subqueries); function allowlist; `SQLITE_LIMIT_ATTACHED=0` and other limits; progress-handler deadline; row cap (truncate + `truncated: true`); output-byte cap |
| Output | canonical SQL (`tree.sql("sqlite")`) | `QueryResult(columns, rows, row_count, truncated, elapsed_ms)` |

Gate 2 executes **sqlglot's canonical re-serialization** of the tree Gate 1 checked, not the raw
model text. What was checked is what runs, so comment or whitespace tricks cannot create a parser
differential. Column-level entitlement is deliberately enforced only in Gate 2, because SQLite
resolves aliases and `*` itself (see [ADR-001](decisions/ADR-001-two-independent-sql-gates.md)).

`tests/unit/test_executor.py` calls the executor **without** Gate 1 to prove Gate 2 holds on its own.

## Schema minimization

`catalog/entitled_schema.py` builds `CREATE TABLE` DDL from a trusted, server-side read-only
connection, filtered to the principal's grants. The model never sees `email`, `balance` or
`internal_payroll` unless the principal is entitled to them. If the model guesses a hidden name
anyway, Gate 2 denies the read.

## Module map (`src/sqlsmith`)

| Module | Responsibility |
|---|---|
| `__init__.py` | version, `PRODUCTION_APPROVED = False` |
| `config.py` | `Settings.from_env()`, validation, refusal of unsafe configs |
| `fixtures.py` | synthetic tenant DBs `alpha`/`beta` and demo entitlements (from N33) |
| `api/app.py` | FastAPI factory `create_app`, routes, error handlers, security headers, demo UI |
| `api/service.py` | `Gateway` pipeline, `ApiError`, audit/metrics wrapper |
| `api/contracts.py` | Pydantic request/response models (`extra="forbid"` on requests) |
| `api/static/` | demo UI (vanilla JS, strict CSP, `textContent` only) |
| `security/identity.py` | API-key authenticator (SHA-256 digests, constant-time compare) |
| `security/entitlements.py` | `Principal`, `EntitlementStore` (Python mapping or YAML) |
| `security/sql_policy.py` | Gate 1 |
| `security/guards.py` | `TokenBucket`, `CapacityGate` (from N28) |
| `execution/sqlite_readonly.py` | Gate 2 |
| `catalog/entitled_schema.py` | entitled DDL for the prompt and `/v1/schema` |
| `inference/prompt_builder.py` | frozen N24 prompt contract, `extract_sql` |
| `inference/mock_backend.py` | deterministic rule-based generator (some rules are deliberately hostile) |
| `inference/qwen_peft_backend.py` | Qwen2.5-Coder + LoRA, 4-bit NF4, adapter SHA verification |
| `observability/audit.py`, `metrics.py` | redacted audit log, per-app Prometheus registry |
| `artifacts/` | path resolver, directory manifests, registry verification, copy-verify |
| `cli.py` | `sqlsmith serve / demo / fixtures / artifacts …` |

## HTTP API

| Route | Auth | Purpose |
|---|---|---|
| `GET /health` | none | liveness only |
| `GET /ready` | none | backend loaded + tenant DBs present (503 if not) |
| `GET /metrics` | `X-API-Key` | Prometheus text format |
| `GET /v1/schema` | key + tenant | the caller's entitled DDL |
| `POST /v1/validate` | key + tenant | Gate 1 only, no execution |
| `POST /v1/execute` | key + tenant | caller SQL through both gates |
| `POST /v1/generate` | key + tenant | propose SQL + policy verdict, never executes |
| `POST /v1/generate-execute` | key + tenant | full pipeline |
| `GET /`, `/demo/session`, `/static/*` | none | demo UI, **only** when `SQLSMITH_ENV` is `local`/`ci` |

`X-Tenant-Id` is required on every data route and must equal the tenant bound to the key's
principal. It is checked, never trusted.

## Error codes

All errors share one shape: `{"request_id", "error": {"code", "message"}, "proposed_sql"?}`.

| Public code | HTTP | Stage |
|---|---|---|
| `unauthenticated` | 401 | identity |
| `tenant_mismatch` | 403 | tenant binding |
| `rate_limited` | 429 | admission |
| `capacity_exceeded` | 503 | admission |
| `backend_not_ready` | 503 | model |
| `mock_no_match`, `prompt_too_long` | 422 | model |
| `empty_sql`, `sql_too_long`, `invalid_characters`, `parse_error`, `comment_not_allowed`, `multiple_statements`, `not_select`, `set_operation_not_allowed`, `cte_not_allowed`, `forbidden_operation`, `function_not_allowed`, `qualified_reference`, `table_function_not_allowed`, `table_not_authorized`, `no_table` | 422 | Gate 1 |
| `query_rejected` | 422 | Gate 2 (unauthorized **or** nonexistent reference) |
| `deadline_exceeded`, `output_limit_exceeded`, `database_unavailable`, `invalid_budget` | 422 | Gate 2 |
| `invalid_request` | 422 | request validation (body is never echoed) |
| `internal_error` | 500 | unexpected; details only in server logs |

### No schema-existence oracle

SQLite raises `no such column` for a missing column and `not authorized` for a denied one. If
those surfaced differently, a caller could map hidden schema. The gateway collapses both into
`query_rejected`, and the audit log keeps the precise internal reason (`denied_by_database` or
`execution_error`). Gate 1 checks tables against the allowlist before existence, so it leaks
nothing either. Tested in `tests/security/test_gates.py`; see
[ADR-003](decisions/ADR-003-no-schema-existence-oracle.md).

## Audit and metrics

Audit event fields (`AUDIT_FIELDS`, complete schema): `request_id, timestamp_utc, route, outcome,
reason, principal_hash, tenant_hash, question_sha256, sql_sha256, backend, elapsed_ms`.
No question text, SQL text, schema, keys or row values. Principal and tenant are 16-hex SHA-256
prefixes. Events go to an in-memory ring buffer (last 1,000) and optionally to JSONL at
`SQLSMITH_AUDIT_PATH`.

Metrics: `sqlsmith_requests_total{route,reason}`, `sqlsmith_request_duration_seconds{route}`,
`sqlsmith_generation_duration_seconds{backend}`.

## Configuration

| Variable | Default | Notes |
|---|---|---|
| `SQLSMITH_ENV` | `local` | `local`, `ci`, `colab`, `staging`; `production` is refused |
| `SQLSMITH_BACKEND` | `mock` | `mock` (local/ci/colab only) or `qwen` |
| `SQLSMITH_HOST` / `SQLSMITH_PORT` | `127.0.0.1` / `8000` | non-loopback refused unless … |
| `SQLSMITH_ENABLE_PUBLIC_LISTENER` | `false` | … this is `true` (containers only) |
| `SQLSMITH_ARTIFACT_ROOT` | none | root for logical artifact paths |
| `SQLSMITH_MODEL_ID` | `Qwen/Qwen2.5-Coder-7B-Instruct` | base model |
| `SQLSMITH_ADAPTER_REL` | `models/sft_v3/V3-02/main_400/best_adapter` | resolved under the artifact root |
| `SQLSMITH_ADAPTER_DIR` | none | absolute adapter dir (overrides REL) |
| `SQLSMITH_EXPECTED_ADAPTER_SHA256` | none | **required** for `qwen`; 64 lowercase hex |
| `SQLSMITH_FIXTURE_DIR` | `<tmp>/sqlsmith-fixtures` | synthetic DBs are rebuilt at startup |
| `SQLSMITH_ENTITLEMENTS_FILE` | none | YAML (see `configs/entitlements.example.yaml`) |
| `SQLSMITH_API_KEYS` | empty | `subject:key,…`; required outside local/ci; empty ⇒ random demo keys |
| `SQLSMITH_RATE_BURST` / `SQLSMITH_RATE_PER_SECOND` | `12` / `4.0` | per principal, per process |
| `SQLSMITH_MAX_CONCURRENCY` | `4` | non-blocking admission |
| `SQLSMITH_MAX_ROWS` / `SQLSMITH_MAX_OUTPUT_BYTES` | `50` / `64000` | result budget |
| `SQLSMITH_QUERY_DEADLINE_MS` | `1500` | advisory progress-handler deadline |
| `SQLSMITH_AUDIT_PATH` | none | JSONL audit sink |
| `SQLSMITH_ENABLE_DEMO_UI` | `true` | effective only in local/ci |
| `SQLSMITH_PRODUCTION_APPROVED` | — | setting it to true raises `ConfigError` |
| `SQLSMITH_PROJECT_ROOT` | — | legacy alias accepted by the artifact resolver |

## Backends

- **mock** (`inference/mock_backend.py`): deterministic regex rules over the fixture
  vocabulary. Several rules intentionally propose forbidden SQL (`DROP TABLE`, restricted columns,
  payroll) to exercise the gates. It is not a model-quality measurement.
- **qwen** (`inference/qwen_peft_backend.py`): before loading, verifies that
  `adapter_config.json` declares the configured base and that `adapter_model.safetensors` matches
  the pinned SHA-256. Then it loads the base in 4-bit NF4 (fp16 compute, no double quantization)
  plus the PEFT adapter and decodes greedily with 256 new tokens and an 8,192-token prompt cap
  (the N24/N27 frozen settings). Generation is serialized per process with a lock. Heavy imports
  are lazy; CI never installs torch.

The system prompt is byte-identical to Notebook 24 (SHA-256 `803339f5…afd9938`, pinned in
`tests/unit/test_components.py`).
