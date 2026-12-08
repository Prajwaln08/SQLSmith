# SQLSmith

**Privacy-first text-to-SQL: fine-tuned open-weight Qwen2.5-Coder models behind an entitlement-aware, read-only SQL gateway.**

[![ci](https://github.com/Prajwaln08/SQLSmith/actions/workflows/ci.yml/badge.svg)](https://github.com/Prajwaln08/SQLSmith/actions/workflows/ci.yml)
[![security](https://github.com/Prajwaln08/SQLSmith/actions/workflows/security.yml/badge.svg)](https://github.com/Prajwaln08/SQLSmith/actions/workflows/security.yml)
![python](https://img.shields.io/badge/python-3.11%20%7C%203.12%20%7C%203.13-blue)
![license](https://img.shields.io/badge/license-MIT-green)
![status](https://img.shields.io/badge/status-research%20%C2%B7%20PRODUCTION__NO__GO-orange)
[![live demo](https://img.shields.io/badge/live%20demo-sqlsmith.onrender.com-6f42c1)](https://sqlsmith.onrender.com)

> **Live demo: https://sqlsmith.onrender.com.** It uses the mock model and synthetic data, and runs on a free
> instance that sleeps when idle, so the first visit can take about a minute to wake it.

Banks, insurers and hospitals often cannot send their schemas or data to an external LLM API. SQLSmith asks whether a **1.5B–7B open model running on one GPU inside the network** can answer analysts' questions in SQL, and whether it can be wrapped in controls a security team would accept.

It has two halves:

1. **Research (36 notebooks, Milestones A–G):** baselines, QLoRA fine-tuning (V1→V3), database-disjoint Spider + BIRD training data, a sealed 828-question holdout, paired bootstrap statistics, serving benchmarks and threat modelling.
2. **Engineering (`src/sqlsmith`):** a tested FastAPI gateway where **the model only proposes SQL**. The proposal is untrusted. It must pass an AST policy, per-user table/column entitlements, and a read-only SQLite authorizer before anything runs.

| A permitted question | A blocked one: the model asked for a column alice may not read |
| --- | --- |
| ![Allowed query](docs/assets/demo-allowed.png) | ![Denied query](docs/assets/demo-denied.png) |

---

## Try it in two minutes (CPU only, no model download)

**Just want to look?** Open the live demo at https://sqlsmith.onrender.com. Nothing to install.

**Run it on your own machine:**

```bash
git clone https://github.com/Prajwaln08/SQLSmith.git && cd SQLSmith
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
sqlsmith demo
```

`sqlsmith demo` runs the whole pipeline in your terminal. On Windows, activate with `.venv\Scripts\Activate.ps1`.

| Command | What it does |
| --- | --- |
| `sqlsmith serve` | Starts the demo UI on your machine at `http://127.0.0.1:8077` (API docs at `/docs`). Use `--port N` if 8077 is taken. |
| `pytest -q` | Runs the full test suite (about a second) |

Or with Docker (the container is hardened: read-only root filesystem, non-root, no capabilities, loopback only):

```bash
docker compose -f deployment/docker/compose.local.yaml up --build
```

The default **mock backend** answers the demo questions deterministically on CPU. Some of its mappings are deliberately hostile (a restricted column, a payroll table, `DROP TABLE`). They show the gateway stays safe even when the model proposes something it must not run. The real backend (`SQLSMITH_BACKEND=qwen`) loads Qwen2.5-Coder + a LoRA adapter in 4-bit on an NVIDIA GPU, after checking the adapter against a pinned SHA-256.

---

## How a request flows

```mermaid
flowchart LR
    U[Caller<br/>API key + tenant] --> A[Authenticate<br/>bind tenant]
    A --> R[Rate limit<br/>admission gate]
    R --> S[Entitled schema<br/>only granted columns]
    S --> M[Model proposes SQL<br/><i>untrusted</i>]
    M --> P[Gate 1 · AST policy<br/>one SELECT, entitled tables,<br/>no comments/PRAGMA/ATTACH]
    P --> D[Gate 2 · SQLite mode=ro<br/>query_only + column-level<br/>authorizer, deadline, caps]
    D --> O[Bounded result<br/>+ redacted audit event]
```

What the design guarantees, and which tests prove it:

| Property | How | Tests |
| --- | --- | --- |
| The model never sees what the user can't read | Prompt schema is rendered from the user's grants only | `tests/unit/test_components.py` |
| Writes, DDL, `ATTACH`, `PRAGMA`, comments and multiple statements never run | sqlglot AST gate **and** SQLite authorizer deny-by-default | `test_sql_policy.py`, `test_executor.py` |
| Column entitlements hold through `*`, aliases, `WHERE`/`ORDER BY`/`GROUP BY` and subqueries | Enforced by the **database engine**, not re-implemented in Python | `test_executor.py` (runs *without* the AST gate) |
| A caller can't switch tenants | Tenant header must match the tenant bound to the key | `tests/integration/test_api.py` |
| The API isn't a schema-probing oracle | "unauthorized" and "doesn't exist" return the same `query_rejected` | `tests/security/test_gates.py` |
| Audit logs hold no SQL, questions, keys or row values | Fixed schema of hashes and reason codes | `tests/security/test_gates.py` |
| Bounded cost | Rate limit, admission gate, query deadline, row and byte caps | `test_api.py`, `test_executor.py` |
| It can't be switched to "production" by config | `SQLSMITH_ENV=production` and `SQLSMITH_PRODUCTION_APPROVED=true` both refuse to start | `test_gates.py` |

The SQL policy and authorizer test matrices are carried over from the research notebooks (N33: 5 positive, 10 authorization and 12 unsafe-SQL cases; N34: a 20-case adversarial matrix, resource limits, and 64 concurrent tenant-isolation checks). Details: [Architecture](docs/ARCHITECTURE.md) · [Security model](docs/SECURITY_MODEL.md).

---

## Research results

All scores are execution-based. Full context, caveats and per-difficulty breakdowns are in the [model card](docs/MODEL_CARD.md).

**Spider 1.0 dev** (1,034 questions, official test-suite evaluator, `--etype exec`) and **BIRD dev** (1,534 questions):

| Model | Spider base | Spider V1 | Spider V2 | BIRD base | BIRD V1 | BIRD V2 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Qwen2.5-Coder-1.5B | 42.50 | 59.38 | **60.90** | 21.97 | **26.21** | 25.10 |
| Qwen2.5-Coder-7B | 73.20 | **75.15** | 74.80 | **51.43** | 48.83 | 48.57 |

Fine-tuning on Spider alone lifted the 1.5B model by about 17 points, but the 7B model *lost* ground on BIRD. That regression motivated **V3**: a mixed Spider + BIRD recipe, with BIRD split by database and an 828-question holdout sealed before training.

**V3 on the sealed internal holdout** (828 questions from BIRD *training* databases never seen in training; SQLite result agreement, **not** official BIRD test accuracy):

| Model | Correct / 828 | Agreement | Δ vs base (95% DB-cluster bootstrap CI) |
| --- | ---: | ---: | --- |
| 1.5B base → **1.5B V3 natural** | 178 → **229** | 21.50% → **27.66%** | **+6.16 pp [+1.99, +10.67]** |
| 7B base → **7B V3 natural** | 481 → **495** | 58.09% → **59.78%** | +1.69 pp [−0.70, +4.13]: *not decisive* |

**Serving on one T4** (N25, frozen 32-question workload, 4-bit): 7B V3 had p50 6.4 s, p95 10.1 s and a 6.6 GiB VRAM peak; 1.5B V3 had p50 6.6 s and a 1.5 GiB peak. These figures depend on the workload and hardware; they are not SLAs.

The honest summary: **the small model benefits clearly from fine-tuning; for 7B, fine-tuning is at best a small improvement, and the main value of the project is the gated serving architecture around it.**

---

## Status: research complete, production NO-GO

| Done and evidenced | Open (all nine production control categories) |
| --- | --- |
| Baselines, V1–V3 training, holdout evaluation, statistics | OIDC/IAM instead of API keys (IAM-01) |
| Qwen 7B/1.5B real inference in Colab (N27/N32) | PostgreSQL roles + RLS instead of SQLite fixtures (DB-02) |
| Tested gateway package, CPU container, CI | Hard (process-isolated) query deadlines (RES-03) |
| STRIDE threat model, risk matrix, synthetic adversarial tests | TLS, distributed rate limiting, secret rotation (NET-04) |
| Artifact registry, hashing, copy-verify and restore tooling | **Real GPU Docker host run**: recipe ready, never executed (CAP-08) |
| | Independent security review; real permission scenarios (SQL-06, REAL-09) |

The full list and the evidence for each item are in [docs/SECURITY_MODEL.md](docs/SECURITY_MODEL.md) and [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).

---

## Repository map

```text
src/sqlsmith/          api/ (FastAPI app, contracts, pipeline) · security/ (AST policy, identity,
                       entitlements, rate limits) · execution/ (read-only SQLite) · catalog/ ·
                       inference/ (prompt contract, mock, Qwen+PEFT) · observability/ · artifacts/
tests/                 unit · integration · security · contracts · opt-in GPU smoke
notebooks/             01–36: the complete research record, unchanged (see docs/RESEARCH_HISTORY.md)
configs/               model registry, example entitlements, environment profiles
artifacts/manifests/   registry of the >100 GB of models/data kept OUTSIDE Git
deployment/docker/     CPU image + compose (verified) · GPU image + compose (not yet verified)
scripts/               smoke tests, Drive inventory, backup/verify/restore checks
docs/                  architecture, security, model card, runbooks, ADRs, migration audit
```

## Documentation

| | |
| --- | --- |
| [Architecture](docs/ARCHITECTURE.md) | Pipeline, modules, error codes, configuration |
| [Security model](docs/SECURITY_MODEL.md) | Threats, the nine control categories, what is and isn't covered |
| [Model card](docs/MODEL_CARD.md) | Models, data, prompt, results and their caveats |
| [Research history](docs/RESEARCH_HISTORY.md) | Milestones A–G and the notebook index |
| [Local development](docs/LOCAL_DEVELOPMENT.md) · [Colab GPU runbook](docs/COLAB_GPU_RUNBOOK.md) | Running it |
| [Deployment](docs/DEPLOYMENT.md) · [Artifacts & migration](docs/ARTIFACTS_AND_MIGRATION.md) | Testing ladder, containers, backups, the Drive deletion gate |
| [Decisions (ADRs)](docs/decisions/) · [Migration audit](docs/MIGRATION_AUDIT.md) · [Changes](CHANGES.md) | Why things are the way they are |

## Licensing

The code and docs are [MIT](LICENSE). **No datasets or model weights are in this repository.** Spider and BIRD (CC BY-SA 4.0) and Qwen2.5-Coder keep their own licenses. Check them before any redistribution or commercial use.
