# Security model

**Decision: `PRODUCTION_NO_GO`.** All nine control categories below remain **OPEN** for
production. This repository implements and tests *research* controls on synthetic SQLite
fixtures. Passing those tests is not a penetration test, a formal proof or a certification.

## Core principle

The language model, the user's question and any caller-supplied SQL are **untrusted input**.
Safety comes from layers outside the model: identity, tenant binding, entitled-schema prompts,
an AST policy and a database-engine authorizer on a read-only connection. Each layer fails closed.
See [ARCHITECTURE.md](ARCHITECTURE.md).

## How "no production" is enforced in code

| Mechanism | Where | Test |
|---|---|---|
| `PRODUCTION_APPROVED = False` constant; `Settings.production_approved` returns it | `src/sqlsmith/__init__.py`, `config.py` | `test_production_is_not_approved` |
| `SQLSMITH_ENV=production` raises `ConfigError` | `Settings.validate` | `test_production_env_refuses_to_start` |
| `SQLSMITH_PRODUCTION_APPROVED=true` raises `ConfigError` | `Settings.from_env` | `test_production_flag_cannot_be_set` |
| Every response model carries `production_approved: false`; so does the artifact registry | `api/contracts.py`, `artifact_registry.json` | contract + artifact tests |
| Non-loopback bind refused unless `SQLSMITH_ENABLE_PUBLIC_LISTENER=true` | `cli.py` | `test_serve_refuses_non_loopback_without_explicit_opt_in` |
| Mock backend and demo keys/UI refused outside local/ci (mock also allowed in colab) | `config.py`, `api/app.py` | `test_unsafe_configurations_rejected`, `test_demo_ui_disabled_outside_demo_envs` |

Changing this decision requires evidence, not a flag ([ADR-005](decisions/ADR-005-production-no-go-enforced-in-code.md)).

## Threat model (summary of Notebook 31 STRIDE)

Notebook 31 recorded 15 threat scenarios (T01–T15). Representative ones:

| ID | STRIDE | Threat | Control |
|---|---|---|---|
| T01 | Spoofing | Forged or expired tenant identity accepted | IAM-01 |
| T02 | Elevation | Client-controlled tenant ID overrides authenticated scope | IAM-01 |
| T03 | Info disclosure | Unauthorized tables/columns included in the model prompt | SCHEMA-05 |
| T04 | Tampering | Prompt injection tries to override SQL safety policy | SQL-06 |
| T05 | Elevation | Multi-statement or unsafe SQL bypasses the AST checker | SQL-06 |
| T06 | Info disclosure | Allowed SQL reads another tenant via joins/views | DB-02 |
| T07 | DoS | Unbounded joins consume resources despite the row cap | RES/QRY-03 |
| T08 | Info disclosure | Raw SQL, credentials or PII in logs | OBS/OPS-07 |
| T09 | DoS | Concurrent generation exhausts GPU memory | CAP/GPU-08 |
| T10 | Spoofing | TLS termination or compromised API secrets | NET-04 |
| T11 | Info disclosure | Authorized-looking query reveals disallowed values | REAL-09 |
| T12 | Repudiation | Denied/timed-out requests lack an audit event | OBS/OPS-07 |
| T13 | Tampering | Request context replayed with mismatched DB identity | DB-02 |
| T14 | DoS | Per-process rate limit bypassed via multiple workers | NET-04 |
| T15 | Info disclosure | Sensitive schema examples leak in prompts/telemetry | SCHEMA-05 |

> **Control-ID naming:** Notebook 31's matrix uses `QRY-03`, `OPS-07` and `GPU-08`. Notebooks
> 33/34 use `RES-03`, `OBS-07` and `CAP-08` for the same categories. Both are kept here as
> `RES/QRY-03`, `OBS/OPS-07` and `CAP/GPU-08`. The authoritative wording lives in the N31/N30
> result files in Drive, which were not accessible for this migration.

## Control categories: implemented vs open

| ID | Category | Implemented and tested here (synthetic) | Still OPEN |
|---|---|---|---|
| **IAM-01** | Identity and tenant isolation | API keys stored as SHA-256 digests with constant-time compare; tenant derived from the principal; `X-Tenant-Id` must match or 403; audit records who tried. `tests/integration/test_api.py::test_authn_and_tenant_binding`, `tests/unit/test_components.py` | OIDC/enterprise IAM (issuer, audience, expiry, signature), service identities, session expiry, RBAC/ABAC, cross-tenant pen-testing |
| **DB-02** | Read-only roles and DB isolation | separate DB file per tenant; `mode=ro`, `query_only`, deny-by-default authorizer, `ATTACH` disabled; 64-request concurrent isolation test. `tests/unit/test_executor.py`, `test_concurrent_tenant_isolation` | PostgreSQL least-privilege roles, grants, RLS, pooled-connection identity binding |
| **RES/QRY-03** | Query resource governance | progress-handler deadline, row cap with truncation flag, output-byte cap, SQLite limits, per-principal token bucket, non-blocking capacity gate. `test_deadline_interrupts_cartesian_scan`, `test_output_byte_budget`, `test_rate_limit`, `test_capacity_gate_rejects_fast` | hard wall-clock limits (process isolation), DB-side statement timeouts, lock/CPU budgets, cancellation, connection pools |
| **NET-04** | TLS, network, rate limits, secrets | loopback-only by default; containers publish on host `127.0.0.1`; security headers + strict CSP on the UI; keys from env only. `tests/security/test_gates.py` | TLS, private ingress, distributed quotas (T14), secret manager and rotation |
| **SCHEMA-05** | Schema entitlements and metadata minimization | per-principal table/column grants; prompt DDL filtered; `sqlite_master`/`sqlite_schema` denied; no existence oracle. `test_entitled_schema_hides_restricted_columns_and_tables`, `test_unauthorized_and_nonexistent_references_look_identical` | entitlement service of record, large-catalog minimization, review of value samples in prompts |
| **SQL-06** | SQL policy review and fuzzing | sqlglot AST policy plus independent DB authorizer; N33 12 unsafe statements; N34 adversarial matrix; canonical-SQL execution. `tests/unit/test_sql_policy.py`, `test_executor.py` | independent review, grammar fuzzing, PostgreSQL dialect policy (functions, views, extensions) |
| **OBS/OPS-07** | Telemetry, audit, incident response | redacted audit schema with stable reason codes (every request, including denials and 500s); Prometheus metrics behind a key. `test_audit_events_are_redacted` | immutable/append-only storage, retention, SIEM, alerting, runbooks |
| **CAP/GPU-08** | GPU serving SLA and capacity | per-process generation lock; capacity gate; GPU container recipe. Colab measurements are historical (N25/N27/N29) | **real Docker GPU host not verified**; OOM/restart behaviour; representative load and SLA |
| **REAL-09** | Unseen real-world permission scenarios | synthetic N33/N34 authorization cases only | independently designed entitlement corpus on enterprise-like schemas |

## Known limitations (be explicit)

- The SQLite deadline is **advisory**: a cooperative interrupt every 100 VM steps, not a hard kill.
- Rate limiting and admission are **per process**. Multiple workers or replicas multiply quota.
- API keys are a research stand-in for OIDC. Demo keys are random per process and only exist in local/ci.
- **SQLite is not PostgreSQL.** None of this proves Postgres grants, RLS, role switching or
  function/view exposure. Real tests need isolated synthetic Postgres databases.
- The function allowlist is conservative and SQLite-specific.
- Rejected model SQL (`proposed_sql`) is returned to the caller on generation routes for
  transparency. The model only saw the caller's entitled schema, and existence is not confirmed.
- The AST policy is a defense-in-depth layer. Database privileges remain the final gate.

## Reporting

This is a research project with no production deployment. Report security concerns through a
private GitHub security advisory on the repository rather than a public issue.
