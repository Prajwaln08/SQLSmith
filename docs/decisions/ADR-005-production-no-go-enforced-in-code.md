# ADR-005: PRODUCTION_NO_GO enforced in code

**Status:** Accepted (2026-12-08)

## Context

Milestones E–G ended in `PRODUCTION_NO_GO` with nine open control categories and no Docker GPU
host evidence. A README sentence can drift, and an env flag can be flipped by accident or under
deadline pressure.

## Decision

- `sqlsmith.PRODUCTION_APPROVED = False` is a constant. `Settings.production_approved` returns it.
- `SQLSMITH_ENV=production` and `SQLSMITH_PRODUCTION_APPROVED=true` both raise `ConfigError` at startup.
- Every API response model and the artifact registry declare `production_approved: false`.
- Non-loopback binds need an explicit `SQLSMITH_ENABLE_PUBLIC_LISTENER=true`. The `qwen` backend
  needs a pinned adapter hash. `staging` needs configured API keys and forbids the mock.
- `tests/security/test_gates.py` locks all of the above.

## Consequences

- Flipping the decision requires a reviewed code change backed by the evidence in
  [SECURITY_MODEL.md](../SECURITY_MODEL.md) and [DEPLOYMENT.md](../DEPLOYMENT.md), not a config edit.
- Staging experiments still run under `SQLSMITH_ENV=staging` with explicit keys.
