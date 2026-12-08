# Migration audit (Step A): from notebooks to a package

Audit date: 2026-12-08. Source: a fresh clone of `https://github.com/Prajwaln08/SQLSmith` (`main`
at `2f1601b "test evidence done"`), plus the project handoff document. Promise: **no notebook,
report or artifact was deleted, renamed or edited.**

## Repository before this change

```text
README.md                      # stale: "Last updated 25 November 2026", Milestones A/B only
notebooks/01_…ipynb … 36_G_SQLSmith_Single_File_Milestone.ipynb   # 36 notebooks
```

- No Python package, `pyproject.toml`, tests, CI, Dockerfiles, LICENSE or `.gitignore`.
- Single branch `main`, no tags. Working tree about 8 MB. The largest file is
  `02_Spider_Error_Analysis.ipynb` (~522 KB). No large binaries are tracked.
- Notebook 21 exists only as `21_V3_Data_Provenance_and_Holdout_Design_v1_5.ipynb`. The earlier
  file was deleted in commit `8f1022d` and remains in history.
- Notebook "G" from the handoff is numbered **36** in the repo.

### Secrets scan

All 36 notebooks (sources and outputs) were scanned for Hugging Face (`hf_…`), GitHub
(`ghp_…`, `github_pat_…`), OpenAI-style (`sk-…`) and AWS (`AKIA…`) token patterns.
**0 matches.** Notebook outputs were left unchanged.

### Where the working code lived

| Location | Contents |
|---|---|
| `notebooks/36_G_SQLSmith_Single_File_Milestone.ipynb`, cell `SOURCE_ZIP_B64` | base64 ZIP of the **N32 source package**, 16,544 bytes, SHA-256 `44c54b2af6251ac2de30b41bcffb063d290bbfbb77dbb2aac639e4f23eb4c06f`. This **matches** the hash recorded in the handoff. 18 entries: `sqlsmith_service/{app,execution,security,fixture,__init__}.py`, `sqlsmith_n28/{gateway,hardening,__init__}.py`, `sqlsmith_n32/{app,model,__init__}.py`, `tests/test_app.py`, `Dockerfile`, `docker-compose.yml`, `.dockerignore`, `requirements.txt`, `host_smoke.py`, `README.md` |
| Notebook 33 §3–§11 | synthetic tenants, entitlements, column-level authorizer gateway, test matrices |
| Notebook 34 §5–§11 | frozen N33 gateway (SHA-asserted), adversarial/resource/concurrency matrices |
| Notebooks 24/25/27 | frozen system prompt, prompt template, decoding settings |

## Old → new mapping

| Research source | New location |
|---|---|
| `sqlsmith_service/security.py` (sqlglot policy) | `src/sqlsmith/security/sql_policy.py` |
| `sqlsmith_service/execution.py` + N33 §5 column authorizer | `src/sqlsmith/execution/sqlite_readonly.py` |
| `sqlsmith_n28/hardening.py` (`TokenBucket`, `CapacityGate`, `DemoAuth`) | `src/sqlsmith/security/guards.py` + `security/identity.py` |
| N33 §4 `ENTITLEMENTS`, `Tenant` | `src/sqlsmith/security/entitlements.py`, `src/sqlsmith/fixtures.py` |
| `sqlsmith_service/fixture.py` + N33 §3 fixtures | `src/sqlsmith/fixtures.py` |
| `sqlsmith_n32/model.py` | `src/sqlsmith/inference/qwen_peft_backend.py` + `inference/prompt_builder.py` |
| N27 `MockBackend` / N32 mock mode | `src/sqlsmith/inference/mock_backend.py` |
| `sqlsmith_n32/app.py` + `sqlsmith_service/app.py` + `sqlsmith_n28/gateway.py` | `src/sqlsmith/api/app.py` + `api/service.py` + `api/contracts.py` |
| N28/N33 in-memory audit lists | `src/sqlsmith/observability/audit.py` |
| N32 Prometheus counters | `src/sqlsmith/observability/metrics.py` |
| Handoff §6.4/§6.5/§7.5 snippets | `src/sqlsmith/artifacts/` + `scripts/*.py` |
| `host_smoke.py` | `scripts/gpu_host_smoke.py` |
| `tests/test_app.py` | `tests/integration/test_api.py` (expanded) |
| N33 §6–§11 and N34 §6–§11 matrices | `tests/unit/test_executor.py`, `tests/unit/test_sql_policy.py`, `tests/integration/test_api.py`, `tests/security/test_gates.py` |
| `Dockerfile`, `docker-compose.yml` | `deployment/docker/Dockerfile.gpu`, `compose.gpu.yaml` (+ new CPU variants) |
| `requirements.txt` | `pyproject.toml` (core + `[gpu]` + `[dev]` extras) |

The handoff was copied unchanged to
[`docs/SQLSmith_COMPLETE_PROJECT_HANDOFF_LOCAL_COLAB_CLAUDE.md`](SQLSmith_COMPLETE_PROJECT_HANDOFF_LOCAL_COLAB_CLAUDE.md).

## Behaviour differences vs the research code (intentional)

| Area | Research | Now | Why |
|---|---|---|---|
| Qualified tables (`main.customers`) | N34 allowed `qualified_main` | rejected at AST (`qualified_reference`); the DB layer alone would still allow `main.` | one simpler rule; no schema-qualified access ([ADR-006](decisions/ADR-006-strict-default-sql-subset.md)) |
| Rows over the cap | N33 rejected (`result_row_limit_exceeded`) | truncated, with `truncated: true` | usable answers; the byte cap still rejects |
| UNION / INTERSECT / EXCEPT, CTEs | N32 allowed; N33/N34 rejected | rejected by default; opt-in via `SqlPolicy(allow_set_operations=…, allow_ctes=…)`; recursive CTEs always denied by the authorizer | keep N33/N34 regression fidelity |
| Comments | N33 regex rejected `--`, `/* */`; N32 ignored them | rejected via sqlglot token comments | parser-based, not regex |
| What executes | N32 canonical SQL in a `LIMIT` wrapper; N33 raw text | sqlglot canonical SQL, `fetchmany(max_rows+1)` | checked = executed, without changing query semantics |
| DB error reporting | N33 distinct reasons | public `query_rejected` for unauthorized **and** nonexistent references; precise reason in audit | no schema-existence oracle ([ADR-003](decisions/ADR-003-no-schema-existence-oracle.md)) |
| `max_new_tokens` | N32 192 | 256 | matches the frozen N24/N27 evaluation protocol |
| Tenant header | N32 fixed `demo`; N33 function argument | `X-Tenant-Id` required on all data routes; must match the principal | IAM-01 |
| API keys | N32 one env key; N28 plaintext map | SHA-256 digests; random demo keys only in local/ci; `SQLSMITH_API_KEYS` otherwise | the authenticator keeps only digests (auto-generated demo keys are also held for the local demo UI) |
| Fixture location | N32 required `/tmp` | `SQLSMITH_FIXTURE_DIR` (default system temp), atomic rebuild | portable across OSes |
| Function allowlist | N32 22 names, N33 13 | union plus a few read-only scalar functions; unknown sqlglot functions limited at AST | consistent policy |

## Not accessible during this migration

- Google Drive contents: models, data, `results/` reports and manifests. No inventory or hashes
  were taken; every registry pin is a placeholder.
- Actual adapter bytes. The reported adapter hashes could not be checked, nor whether they are file or directory digests.
- The N30/N31 result files with the authoritative control-matrix wording. Control IDs here come from
  N33/N34 (`RES-03`, `OBS-07`, `CAP-08`), while the N31 notebook source uses `QRY-03`, `OPS-07`,
  `GPU-08` (see [SECURITY_MODEL.md](SECURITY_MODEL.md)).
- Live GPU hardware. No model inference was run, and no benchmark was re-run or re-scored.
