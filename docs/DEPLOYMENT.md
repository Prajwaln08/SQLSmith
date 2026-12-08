# Deployment status, testing ladder and gates

**Current release decision: `PRODUCTION_NO_GO`.** This page records which evidence exists and
which does not. Nothing here authorizes deployment against real data.

## Testing ladder

| Level | What | Status in this repo |
|---|---|---|
| 0: static | ruff lint + format, importability, secret scan (gitleaks), dependency audit (pip-audit) | **Done**, runs in CI |
| 1: unit (CPU) | AST policy, authorizer, entitlements, budgets, redaction, prompt contract | **Done**: `tests/unit` |
| 2: integration (CPU) | FastAPI + two synthetic tenants + mock backend, positive and negative paths, concurrency isolation | **Done**: `tests/integration`, `tests/security`, `tests/contracts` |
| 3: service runtime (CPU) | loopback container, `/health`, `/ready`, `/metrics`, hardened runtime flags | **Done**: CPU image built and `scripts/smoke_local.py` passed 11/11 locally; repeated in CI |
| 4: real inference (GPU) | frozen Qwen adapter on synthetic questions | **Historical, Colab only** (N27/N32). Re-runnable opt-in via `tests/test_gpu_smoke.py` |
| 5: real GPU Docker host | NVIDIA Container Toolkit, adapter mount, readiness, restarts, memory | **NOT VERIFIED** (N32 `docker_gpu_host_evidence_valid=false`) |
| 6: enterprise staging | isolated PostgreSQL + OIDC + RLS + independent security tests + load | **Not started** |
| 7: production decision | independent control-owner sign-off, license reviews, tested recovery | **Not started → NO-GO** |

CI runs Levels 0–3 on every push and PR. GPU levels are always explicit and opt-in.

## CPU research container (Level 3)

```bash
docker compose -f deployment/docker/compose.local.yaml up --build -d
python scripts/smoke_local.py --url http://127.0.0.1:${SQLSMITH_HOST_PORT:-8077}
docker compose -f deployment/docker/compose.local.yaml down
```

`Dockerfile.cpu` is a two-stage wheel build on `python:3.12-slim` with a non-root UID 10001 and
a healthcheck on `/health`. It runs with `SQLSMITH_ENV=local` and the mock backend. Compose adds
`read_only`, `cap_drop: [ALL]`, `no-new-privileges`, a tmpfs `/tmp`, PID and memory limits, and
publishes only on `127.0.0.1`. It is a demo and CI artifact, not a deployable service.

## Public demo (Render)

The public showcase image is `deployment/docker/Dockerfile.demo`. It runs with
`SQLSMITH_ENV=demo`, which `Settings.validate()` locks down:

- the mock backend only (the Qwen backend is refused);
- the built-in synthetic tenants only (`SQLSMITH_ENTITLEMENTS_FILE` is refused);
- per-process random demo keys only (`SQLSMITH_API_KEYS` is refused), so no real credential can
  ever be handed to a browser;
- no `/metrics` route, because the demo keys are public;
- the UI may be framed only by `https://huggingface.co` (every other environment sends
  `frame-ancestors 'none'`).

All visitors share the demo principals, so demo mode rate-limits **each visitor** with the normal
budget (`SQLSMITH_RATE_BURST` / `SQLSMITH_RATE_PER_SECOND`), keyed by the client address from
`CF-Connecting-IP`, `True-Client-IP` or the first `X-Forwarded-For` entry. The shared per-principal
bucket stays as a backstop at 5x that budget. Render does not document whether those headers can
be spoofed, so assume they can: a visitor who fakes a new address per request escapes their own
bucket but still hits the shared backstop, which is no weaker than one bucket per principal. At
most 10,000 visitor addresses are tracked, only in memory, and they are never logged or audited.
This is a showcase control, not a security boundary.

### Render (current host)

Live at https://sqlsmith.onrender.com (service `sqlsmith`, free plan).

`render.yaml` at the repository root is a Render Blueprint: a free Docker web service built from
`Dockerfile.demo`, health-checked on `/health`, redeployed on every push to `main`. One-time setup:
on https://render.com choose **New → Blueprint**, connect the GitHub repository and apply.
Free services sleep after 15 minutes without traffic; the next visit wakes them in about a minute.

Check a deployment with `python scripts/smoke_local.py --url https://<service>.onrender.com`; in
demo mode it also verifies that `/metrics` is absent.

### Hugging Face Spaces (alternative, needs a PRO account)

Hugging Face now requires a PRO subscription for Docker Spaces. The bundle is kept so the demo can
move there later; `deployment/huggingface/README.md` is the Space card. Deploy by hand:

```bash
python scripts/deploy_hf_space.py --out /tmp/sqlsmith-space
HF_TOKEN=... python scripts/deploy_hf_space.py --space OWNER/sqlsmith
```

The first command only assembles the Space files, so you can inspect them or run
`docker build` on them. The second also creates the Space if needed and uploads the files.

`.github/workflows/deploy-space.yml` redeploys automatically after changes to `src/`,
`pyproject.toml` or the Space files land on `main`. It needs the repository variable `HF_SPACE`
and the secret `HF_TOKEN` (a fine-grained token with write access to that Space only), and it
skips itself when they are missing.

## GPU research container (Level 5, NOT VERIFIED)

`deployment/docker/Dockerfile.gpu` (base `pytorch/pytorch:2.6.0-cuda12.4-cudnn9-runtime`,
`pip install ".[gpu]"`) and `compose.gpu.yaml` carry forward the Notebook 32 design:
`SQLSMITH_ENV=staging`, `qwen` backend, read-only adapter mount at `/models/selected`, required
`SQLSMITH_EXPECTED_ADAPTER_SHA256` and `SQLSMITH_API_KEYS`, demo UI off, hardened runtime flags,
`gpus: all`, host-loopback port.

Procedure on an **authorized, isolated** NVIDIA host:

```bash
export SQLSMITH_ADAPTER_HOST=/abs/path/models/sft_v3/V3-02/main_400/best_adapter
export SQLSMITH_EXPECTED_ADAPTER_SHA256=<pinned value from artifact_registry.json>
export SQLSMITH_API_KEYS="alice:$(python -c 'import secrets;print(secrets.token_urlsafe(32))')"
docker compose -f deployment/docker/compose.gpu.yaml up --build -d
docker compose -f deployment/docker/compose.gpu.yaml logs --tail=80
SQLSMITH_SMOKE_KEY=<alice key> python scripts/gpu_host_smoke.py
```

`gpu_host_smoke.py` writes `gpu_host_smoke_evidence.json`: readiness with `backend=qwen` and
`model_loaded=true`, the adapter SHA reported by the service, the positive request handled
(200, or a 422 policy denial), unauthenticated → 401, metrics present, and
`docker_gpu_host_evidence_valid`. Level 5 may be marked verified only in a PR that attaches this
JSON plus `nvidia-smi` and `docker info` output, and documents restart and OOM behaviour.

## Rollback and restore

- **Code:** releases are Git tags. Roll back by redeploying the previous tag's image. The API
  contract is pinned by `tests/contracts`, so a breaking change must show up there and in `CHANGES.md`.
- **Model:** the adapter is selected only by `SQLSMITH_ADAPTER_REL`/`SQLSMITH_ADAPTER_DIR`
  **and** its pinned SHA-256. Roll back by pointing to the previous registry entry and its hash,
  e.g. the 7B base comparator or the V3-04 balanced adapter. The service refuses to start on a
  hash mismatch, so a half-copied adapter cannot be served.
- **Artifacts:** restore from either independent copy with `sqlsmith artifacts copy`, then
  `scripts/restore_check.py --root <restored>` (registry verification + mock smoke). See
  [ARTIFACTS_AND_MIGRATION.md](ARTIFACTS_AND_MIGRATION.md).
- **Configuration:** local, colab and staging profiles are separate files in
  `configs/environments/`. `production` is rejected by code.

## Gates before any production discussion

1. All nine control categories in [SECURITY_MODEL.md](SECURITY_MODEL.md) closed with evidence
   and an owner sign-off (or a documented, accepted exception).
2. Level 5 evidence (real GPU container), then Level 6 (PostgreSQL roles/RLS, OIDC, TLS,
   secret management, distributed quotas) on isolated synthetic data.
3. An independent security assessment and an independent, prospectively designed permission corpus (REAL-09).
4. Model, dataset and database-rights license reviews.
5. A tested cold restore of the adapter, datasets and evaluation trail ([deletion gate](ARTIFACTS_AND_MIGRATION.md#deletion-gate-handoff-67-do-not-remove-drive-until-all-are-true)).
6. Capacity and SLA targets from **representative** traffic, not the Colab measurements.
