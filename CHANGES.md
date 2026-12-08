# Changes

## Unreleased

### Added
- `SQLSMITH_ENV=demo`, a locked-down public showcase mode: mock backend, built-in synthetic
  tenants and per-process demo keys only; no `/metrics`; framing allowed only by huggingface.co.
- `deployment/docker/Dockerfile.demo` and a Render Blueprint (`render.yaml`) for the public demo,
  redeployed by Render on every push to `main`.
- A Hugging Face Docker Space bundle (`deployment/huggingface/`), `scripts/deploy_hf_space.py`
  and a `deploy-space` workflow, kept as an alternative host (Docker Spaces need HF PRO).
- `scripts/smoke_local.py` understands demo mode and checks that `/metrics` is absent there.
- Per-visitor rate limiting in demo mode, with the shared per-principal bucket kept as a 5x
  backstop and visitor tracking capped at 10,000 addresses (in memory only, never audited).

## 0.7.0 (2026-12-08): local-first engineering package

This release turns the Colab research record into a runnable, tested, documented repository. **No notebook,
model, dataset or historical score was modified.** Production status is unchanged: `PRODUCTION_NO_GO`.

### Added
- `src/sqlsmith/`: an installable package (`pip install -e ".[dev]"`, `sqlsmith` CLI) that consolidates the research
  serving code previously embedded in notebooks 26–36.
- A FastAPI gateway: `/health`, `/ready`, `/metrics` (authenticated), `/v1/schema`, `/v1/validate`, `/v1/execute`,
  `/v1/generate`, `/v1/generate-execute`, plus a local-only demo UI.
- Two independent SQL gates: a sqlglot AST policy, then a read-only SQLite connection with a column-level authorizer.
- Deterministic CPU mock backend; optional Qwen2.5-Coder + PEFT backend with a pinned adapter SHA-256 check.
- 172 tests (unit, integration, security, contract) plus an opt-in GPU smoke. CI runs them on Python 3.11, 3.12
  and 3.13, then builds the CPU container and smoke-tests it.
- Hardened CPU Docker image and compose file (verified); GPU image and compose file (carried forward from N32,
  **not verified**).
- Artifact tooling: path resolver, registry (`artifacts/manifests/artifact_registry.json`), inventory, copy-verify,
  verification and cold-restore check.
- Docs: architecture, security model, model card, research history, runbooks, deployment ladder, migration audit
  and ADRs. README rewritten (the previous one stopped at Milestone B).
- `LICENSE` (MIT, code only), `.env.example`, `uv.lock`, gitleaks configuration, a security workflow (secret scan and
  pip-audit).

### Old → new mapping

| Research source (where it lived) | New location |
| --- | --- |
| `sqlsmith_service/security.py` (N32 archive inside notebook 36) | `src/sqlsmith/security/sql_policy.py` |
| `sqlsmith_service/execution.py` + N33 §5 column authorizer | `src/sqlsmith/execution/sqlite_readonly.py` |
| `sqlsmith_service/fixture.py` + N33 §3 tenant fixtures | `src/sqlsmith/fixtures.py` |
| N33 §4 entitlements | `src/sqlsmith/security/entitlements.py`, `configs/entitlements.example.yaml` |
| `sqlsmith_n28/hardening.py` | `src/sqlsmith/security/guards.py`, `src/sqlsmith/security/identity.py` |
| `sqlsmith_n32/model.py`; prompt from N22/N24/N27 | `src/sqlsmith/inference/qwen_peft_backend.py`, `inference/prompt_builder.py` |
| `sqlsmith_service/app.py`, `sqlsmith_n28/gateway.py`, `sqlsmith_n32/app.py` | `src/sqlsmith/api/app.py`, `api/service.py`, `api/contracts.py` |
| `sqlsmith_n32/host_smoke.py` | `scripts/gpu_host_smoke.py` |
| `sqlsmith_n32/Dockerfile`, `docker-compose.yml` | `deployment/docker/Dockerfile.gpu`, `compose.gpu.yaml` |
| N33/N34 test matrices (notebook cells) | `tests/unit/test_sql_policy.py`, `tests/unit/test_executor.py`, `tests/integration/test_api.py` |
| Handoff §6.4–6.5 inventory/hash snippets | `scripts/inventory_drive.py`, `sqlsmith artifacts …` |
| `SQLSmith_COMPLETE_PROJECT_HANDOFF_LOCAL_COLAB_CLAUDE.md` | `docs/` (versioned copy) |

### Behaviour changes vs. the research code (intentional)
- **Qualified tables** (`main.customers`) are rejected by the AST gate. N34 allowed `main.`; the stricter rule removes
  an ambiguity. The DB authorizer independently still restricts reads to `main`.
- **Row cap:** results over `max_rows` are truncated and flagged with `truncated: true` (N33 rejected them).
- **UNION/INTERSECT/EXCEPT and CTEs** stay off by default (as in N33/N34). They can be enabled via `SqlPolicy`; table
  and column enforcement still applies.
- **What is checked is what runs:** the gateway executes sqlglot's canonical serialization of the tree it validated.
- **No schema-existence oracle:** authorization denials and unknown-identifier errors share the public code
  `query_rejected`. The precise reason goes only to the audit log.
- `max_new_tokens = 256`, following the frozen N24/N27 protocol (the N32 container used 192).
- A tenant header that matches the key's bound tenant is required on every data route (N32 checked a fixed `demo`).
- Demo API keys are random per process and exist only in `local`/`ci` environments (N32 used a single env key).

### Not done (needs resources this environment did not have)
- Google Drive contents, adapter bytes and `results/` reports were not accessible. Registry hashes for those
  artifacts are `FILL_*` placeholders, and no backup or restore is claimed.
- The GPU container has never run on a Docker GPU host. `scripts/gpu_host_smoke.py` produces the evidence when it does.
