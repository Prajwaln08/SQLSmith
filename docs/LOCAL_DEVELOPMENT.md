# Local development

Everything in the core workflow runs on a laptop CPU with **no GPU, no Google Drive and no
100 GB download**: the mock backend plus two synthetic SQLite tenants exercise the full gateway.

Requirements: Python **3.11+** (CI tests 3.11, 3.12, 3.13) and Git. Docker is optional.

## Quickstart

### macOS / Linux

```bash
git clone https://github.com/Prajwaln08/SQLSmith.git
cd SQLSmith
python3 -m venv .venv && source .venv/bin/activate
python -m pip install --upgrade pip
pip install -e '.[dev]'
# unit + integration + security + contract tests (GPU test is skipped)
pytest -q
# in-process end-to-end walkthrough, prints ALLOW/DENY per question
sqlsmith demo
# http://127.0.0.1:8077/  (demo UI) and /docs (OpenAPI)
sqlsmith serve
```

With [uv](https://docs.astral.sh/uv/):

```bash
uv venv --python 3.12 .venv && source .venv/bin/activate
uv pip install -e '.[dev]'
pytest -q
```

### Windows (PowerShell)

```powershell
git clone https://github.com/Prajwaln08/SQLSmith.git
cd SQLSmith
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -e ".[dev]"
pytest -q
sqlsmith demo
sqlsmith serve
```

## What `sqlsmith serve` gives you

On startup it rebuilds the synthetic tenant databases (`alpha`, `beta`), prints one random demo
API key per principal (`alice`, `bob`, `analyst_alpha`; valid for this process only) and binds
to `127.0.0.1`. The demo UI at `/` lets you pick a principal, ask an example question and see each
gate's verdict.

```bash
KEY=<alice key printed at startup>
curl -s http://127.0.0.1:8077/v1/generate-execute \
  -H "X-API-Key: $KEY" -H "X-Tenant-Id: alpha" -H "Content-Type: application/json" \
  -d '{"question":"Show total order amount by region"}'
```

The mock backend answers only the example vocabulary (customers, orders, regions, balances,
emails, payroll, "drop …"). Other questions return `422 mock_no_match`. Some example
questions are designed to be **denied**, which is the point of the demo.

## Docker (CPU)

```bash
docker compose -f deployment/docker/compose.local.yaml up --build
# demo keys appear in the container log; UI at http://127.0.0.1:8077/
# 11 black-box checks
python scripts/smoke_local.py --url http://127.0.0.1:8077
docker compose -f deployment/docker/compose.local.yaml down
```

The container runs as UID 10001 with a read-only root filesystem, `cap_drop: ALL`,
`no-new-privileges`, a 64 MB `/tmp` tmpfs and a 512 MB memory limit. It is published on host
loopback only.

## Configuration

All settings are environment variables; see the full table in
[ARCHITECTURE.md](ARCHITECTURE.md#configuration). Start from `.env.example` and
`configs/environments/local.env`. Useful ones locally:

| Variable | Use |
|---|---|
| `SQLSMITH_PORT` / `sqlsmith serve --port N` | change the local port |
| `SQLSMITH_HOST_PORT` | change the host port published by compose |
| `SQLSMITH_ENTITLEMENTS_FILE=configs/entitlements.example.yaml` | custom principals/grants |
| `SQLSMITH_API_KEYS=alice:<24+ chars>,bob:<…>` | fixed keys instead of random demo keys |
| `SQLSMITH_AUDIT_PATH=var/audit.jsonl` | persist redacted audit events |
| `SQLSMITH_QUERY_DEADLINE_MS`, `SQLSMITH_MAX_ROWS` | tighten budgets |

Never commit `.env`; it is ignored by Git and by the Docker build context.

## Tests and quality gates

```bash
# full CPU suite
pytest -q
# configuration gates, redaction, oracle tests
pytest -q tests/security
# coverage
pytest -q --cov=sqlsmith --cov-report=term
ruff check src tests && ruff format --check src tests
```

| Folder | Covers |
|---|---|
| `tests/unit` | AST policy, executor/authorizer (N33/N34 matrices), identity, guards, prompt contract, catalog, artifacts |
| `tests/integration` | FastAPI end-to-end with two tenants, rate/capacity limits, 64-request concurrent isolation, CLI |
| `tests/security` | production gate, unsafe configs, audit redaction, no schema-existence oracle |
| `tests/contracts` | public routes and response schemas |
| `tests/test_gpu_smoke.py` | **opt-in** real Qwen smoke: `SQLSMITH_RUN_GPU_SMOKE=1 pytest -m gpu` (see [COLAB_GPU_RUNBOOK.md](COLAB_GPU_RUNBOOK.md)) |

CI (`.github/workflows/ci.yml`) runs lint, the format check, tests on 3.11/3.12/3.13 with
coverage, a CPU image build and `scripts/smoke_local.py` against the container.
`.github/workflows/security.yml` runs a gitleaks secret scan and pip-audit.

## Troubleshooting

- **The URL opens a different app, or `Port 8077 is already in use by another service`:** some other
  process (often another project's Docker container) owns the port. `sqlsmith serve` checks this
  before starting and suggests a free port: run `sqlsmith serve --port <free port>` or set
  `SQLSMITH_PORT`. For Docker use `SQLSMITH_HOST_PORT=18080 docker compose … up` and
  `scripts/smoke_local.py --url http://127.0.0.1:18080`. Find the owner with
  `lsof -nP -iTCP:8077 -sTCP:LISTEN` (macOS/Linux). The smoke script refuses to test a service
  whose `/health` is not SQLSmith.
- **zsh: `unrecognized arguments: # …` or `command not found: #`:** interactive zsh does not treat
  `#` as a comment by default. Paste only the command lines, or run `setopt interactive_comments`
  (add it to `~/.zshrc` to make it permanent).
- **`Refusing to bind 0.0.0.0`:** intended. Non-loopback binds need
  `SQLSMITH_ENABLE_PUBLIC_LISTENER=true` and belong only inside an isolated container network.
- **`ConfigError: SQLSMITH_API_KEYS is required outside local/ci`:** set keys, or use `SQLSMITH_ENV=local`.
- **`ConfigError: … NOT production approved`:** `SQLSMITH_ENV=production` is refused by design.
- **`422 mock_no_match`:** the mock only knows the demo vocabulary; use an example question.
- **Apple Silicon / Windows GPUs:** the 4-bit bitsandbytes path targets NVIDIA CUDA. MPS/WSL
  are unverified future experiments. Use the mock locally and Colab or an NVIDIA host for Qwen.
