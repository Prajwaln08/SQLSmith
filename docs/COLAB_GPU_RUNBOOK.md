# Colab GPU runbook

Colab is now a **scarce, optional GPU tool**. Development, tests and the CPU container all run
locally ([LOCAL_DEVELOPMENT.md](LOCAL_DEVELOPMENT.md)). Use a GPU only for what a CPU cannot do.

## Budget policy (credit-conserving)

- Treat the remaining Colab units (owner-reported ~10–14) as a hard reserve.
- **No retraining by default.** Use the frozen `7b_v3_natural` adapter (V3-02) and its matching base.
- Do not re-run Notebooks 23/24/25/27/29 unless a documented code or provenance change requires it.
- Always do the cheap CPU checks first: hash verification, `pytest -q`, mock smoke.
- Prefer the mock (or 1.5B) for service changes, but never infer 7B behaviour from them.
- One model per T4 session. Restart the runtime between heavyweight runs.
- Record `nvidia-smi`, `pip freeze`, model and adapter hashes, generation settings, token counts
  and latency definitions (queue vs generation vs DB time).
- A Colab GPU run is **not** Docker GPU host evidence. Never relabel the N32 gap as closed.
- Use Colab **CPU** runtimes for Drive inventories and hashing (no GPU credits).

## 1. CPU: mount Drive and verify the adapter (no GPU)

```python
from google.colab import drive
drive.mount('/content/drive')

!git clone https://github.com/Prajwaln08/SQLSmith.git /content/SQLSmith
%cd /content/SQLSmith
!pip install -q -e '.[dev]'

import os
os.environ['SQLSMITH_ARTIFACT_ROOT'] = '/content/drive/MyDrive/Prajwal/Projects/SQLSmith'
```

```bash
!sqlsmith artifacts manifest "$SQLSMITH_ARTIFACT_ROOT/models/sft_v3/V3-02/main_400/best_adapter"
!sqlsmith artifacts verify --root "$SQLSMITH_ARTIFACT_ROOT"
!pytest -q
```

Compare the `adapter_model.safetensors` hash with the value recorded by the N23/N27 reports
(see `reported_sha256` in `artifacts/manifests/artifact_registry.json`). The registry notes that
it is still unconfirmed whether the reported hash is a file or a directory digest. Resolve that
before pinning it. **Pin only a hash you have computed from the bytes and matched to the report.**

## 2. GPU: real Qwen smoke (T4, ≤ 3 synthetic questions)

Switch the runtime to a T4 GPU, re-run step 1, then:

```python
os.environ.update(
    {
        "SQLSMITH_ENV": "colab",
        "SQLSMITH_BACKEND": "qwen",
        "SQLSMITH_MODEL_ID": "Qwen/Qwen2.5-Coder-7B-Instruct",
        "SQLSMITH_ADAPTER_REL": "models/sft_v3/V3-02/main_400/best_adapter",
        "SQLSMITH_EXPECTED_ADAPTER_SHA256": "<pinned 64-hex value>",
        "SQLSMITH_API_KEYS": "alice:" + "colab-smoke-key-alice-000000",  # synthetic, session-only
        "SQLSMITH_RUN_GPU_SMOKE": "1",
    }
)
```

```bash
!pip install -q -e '.[gpu]'
!nvidia-smi
!pytest -m gpu -q tests/test_gpu_smoke.py
```

What happens:
1. `Settings.validate()` refuses to start `qwen` without a pinned SHA-256.
2. `verify_adapter` checks `adapter_config.json` → `base_model_name_or_path` and the
   `adapter_model.safetensors` hash **before** any weights load.
3. The base loads in 4-bit NF4 with the PEFT adapter. Decoding is greedy, 256 new tokens,
   8,192-token prompt cap (frozen N24/N27 settings).
4. The test asks two questions over the synthetic fixture. Either outcome (200 or a 422 from the
   gateway) is acceptable, but no returned column may expose `email`.

Save the output, `nvidia-smi` and `pip freeze` to Drive under `results/` with the date. Then
**terminate the GPU session.**

## Safety rules

- Never enable a public listener in Colab or connect to real organizational data.
- Never use the 828-question sealed holdout for tuning or ad-hoc prompting.
- Keep `HF_TOKEN` and similar secrets out of notebooks committed to Git.
- Package versions: the GPU extra pins the N32 ranges (`transformers>=4.55,<4.59`,
  `peft>=0.17,<0.24`, `bitsandbytes>=0.46.1,<0.50`). Confirm against the N23/N32 `pip freeze`
  before treating a run as comparable to historical numbers.
