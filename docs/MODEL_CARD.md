# Model card: SQLSmith Qwen2.5-Coder QLoRA adapters

Research adapters for SQLite text-to-SQL. **Not production approved.** Adapter weights are
**not** in this repository; see [ARTIFACTS_AND_MIGRATION.md](ARTIFACTS_AND_MIGRATION.md).

## Models

| Name | Base | Method | Location (artifact root) | Role |
|---|---|---|---|---|
| `7b_v3_natural` | `Qwen/Qwen2.5-Coder-7B-Instruct` | QLoRA, Spider+BIRD natural mixture, 400 steps (V3-02) | `models/sft_v3/V3-02/main_400/best_adapter` | **primary research candidate** |
| `1.5b_v3_natural` | `Qwen/Qwen2.5-Coder-1.5B-Instruct` | QLoRA, natural mixture, 400 steps (V3-03) | `models/sft_v3/V3-03/main_400/best_adapter` | secondary candidate |
| `7b_v3_balanced` | 7B | QLoRA, balanced mixture, 400 steps (V3-04) | `models/sft_v3/V3-04/main_400/best_adapter` | comparator |
| V2 (1.5B, 7B) | both | one-epoch, checkpoint-selected (1.5B step 246/982, val loss 0.21464; 7B step 369/491, val loss 0.09636) | `models/sft_v2/{1.5b,7b}/epoch1/best_adapter` | historical comparator |
| V1 (1.5B, 7B) | both | Spider-only QLoRA (1.5B 250 steps; 7B 200 steps) | `models/qlora_1p5b_sft_v1/final_adapter`, `models/qlora_7b_sft_v1/main_200/final_adapter` | historical |
| 7B base | 7B | none | n/a | comparator / rollback reference |

A LoRA adapter is not a full model. Reproducing inference needs the base model (revision to be
recorded from the N23 reports), the tokenizer, the PEFT/Transformers/bitsandbytes versions,
the adapter bytes and the prompt contract below.

V1 settings (from the repository README, Notebooks 08/09): 4-bit NF4 base, LoRA on all attention
and MLP projections, loss on SQL answer tokens only. 1.5B: rank/alpha 16/32, max length 1,536,
LR 2e-4, effective batch 8. 7B: rank/alpha 8/16, max length 1,024, LR 1e-4, effective batch 16.
Long examples were dropped, not truncated. Non-reentrant gradient checkpointing fixed
`element 0 of tensors does not require grad`.

## Training data and splits

- **Spider:** 7,931 training examples / 131 databases; internal validation 717 / 15 databases
  (database-disjoint). Spider dev (1,034 / 20 DBs) was never used for parameter updates. Frozen
  train SHA-256 `8d616419…cc504ba` (Notebook 07).
- **BIRD (V3):** `birdsql/bird23-train-filtered` gave 6,601 rows. 2 were unusable and 2 overlapped
  other data, leaving 6,597 records across 69 training databases. Frozen DB-disjoint allocation:
  4,841 train, 928 internal validation, **828 internal holdout** (sealed, never used for
  training or checkpoint selection).
- Supervision is public annotated SQL, not teacher-model distillation.
- The N22 license gate recorded `APPROVED_EXPORT`. That is a notebook gate, **not** an independent legal review.

## Prompt contract (frozen)

System prompt (SHA-256 `803339f5438e3518651f0b70642f3db23d3ee4cb782c78b64f3436f81afd9938`,
identical to Notebook 24, pinned by a test):

```
You are an expert text-to-SQL assistant. Generate exactly one valid SQLite SELECT query. Use only the tables and columns in the schema. Return SQL only, without markdown or explanation.
```

User turn: `Schema:\n<DDL>\n\nQuestion: <question>` plus optional `\n\nEvidence: <evidence>`
(template id `notebook24_full_schema_ddl_with_evidence_v1`). In serving, the DDL contains only
the caller's **entitled** tables and columns.

Decoding: greedy (`do_sample=False`, `num_beams=1`), `max_new_tokens=256`, prompt cap 8,192
tokens, 4-bit NF4 base, fp16 compute, no double quantization.

## Results

### Spider 1.0 dev, official test-suite evaluator (execution accuracy, %)

Evaluator revision `e97acc546ecbee8fa27fa8dbf025ef61493a876c`, `--etype exec`, without
`--plug_value` and `--keep_distinct`.

| Benchmark | 1.5B base | 1.5B V1 | 1.5B V2 | 7B base | 7B V1 | 7B V2 |
|---|---:|---:|---:|---:|---:|---:|
| Spider dev (1,034) | 42.50 | 59.38 | 60.90 | 73.20 | 75.15 | 74.80 |
| BIRD dev (1,534 / 11 DBs), reported | 21.97 | 26.21 | 25.10 | 51.43 | 48.83 | 48.57 |

- 1.5B V1 vs base (paired): 237 fixed, 62 regressed; DB-cluster bootstrap +12.49 to +22.29 pp.
- 7B V1 vs base: 83 fixed, 63 regressed; the interval crossed zero, so read the gain cautiously.
- With one-shot repair of invalid SQL: 1.5B 61.90%, 7B 76.69% (model **+ repair**, not bare checkpoints).
- The 7B fine-tune **regressed** on BIRD dev transfer, which motivated the V3 mixed-domain design.
- BIRD reconciliation note: 1.5B base per-question 335/1,534 (21.84%) vs aggregate ≈337 (21.97%).
  Both are preserved; the historic report was not silently "corrected".
- Spider dev and BIRD dev were used repeatedly during research and are **not pristine** for
  future model selection.

### Internal BIRD-training-derived holdout (828 questions, SQLite result agreement)

| Run | Correct / 828 | Agreement % | Invalid SQL | Mean latency in N24 (s) |
|---|---:|---:|---:|---:|
| 1.5b_base | 178 | 21.4976 | 481 | 2.3904 |
| 1.5b_v1 | 181 | 21.8599 | 456 | 5.4004 |
| 1.5b_v2 | 190 | 22.9469 | 439 | 5.3804 |
| **1.5b_v3_natural** | **229** | **27.6570** | **329** | 5.9900 |
| 7b_base | 481 | 58.0918 | 67 | 3.4320 |
| 7b_v1 | 480 | 57.9710 | 62 | 6.2267 |
| 7b_v2 | 470 | 56.7633 | 61 | 6.4196 |
| **7b_v3_natural** | **495** | **59.7826** | 52 | 6.3095 |
| 7b_v3_balanced | 487 | 58.8164 | 49 | 6.4563 |

Paired DB-cluster bootstrap, 95% CI:
- **7B V3 natural vs 7B base: +1.69 pp, CI [−0.70, +4.13]. Not statistically decisive.**
- 1.5B V3 natural vs 1.5B base: +6.16 pp, CI [+1.99, +10.67]. Stronger internal evidence.

**Caveats:** this is internal SQLite result agreement on a split derived from BIRD *training*
data. It is **not** official BIRD dev or hidden-test execution accuracy. Nine gold-SQL errors were
reported per run. Using the holdout for decisions reduces its independence for later experiments.

### Schema linking (Spider, deterministic)

All-gold-table recall: Top-1 45.74%, Top-3 94.58%, Top-5 99.42%. This is a selection aid, not SQL correctness.

## Serving measurements (historical, Colab)

| Notebook | Setting | Result |
|---|---|---|
| N25 | Tesla T4, frozen 32-question workload, 7B V3 natural | p50 ≈ 6.365 s, p95 ≈ 10.076 s, ≈ 7.97 tok/s, peak VRAM ≈ 6.586 GiB |
| N25 | same, 1.5B V3 natural | p50 ≈ 6.608 s, p95 ≈ 13.260 s, ≈ 8.08 tok/s, peak VRAM ≈ 1.489 GiB |
| N27 | real end-to-end gateway, 3 safe requests per model | 3/3 succeeded each; p50 E2E ≈ 1.102 s (7B), ≈ 4.753 s (1.5B); CPU mock p50 ≈ 0.040 s |
| N29 | real 7B, client concurrency 1/2/4 | serialized on a single T4 |

These numbers are workload-, batch- and device-specific. They are **not** comparable across
notebooks and are **not** SLAs. Colab GPU runs do **not** verify a Docker GPU host (still open;
see [DEPLOYMENT.md](DEPLOYMENT.md)).

## Intended use

- Research and demonstration of small open-weight text-to-SQL behind an independent security gateway.
- Synthetic or explicitly approved non-sensitive SQLite schemas.

## Out of scope

- Production or regulated data; any database without independent read-only privileges.
- Treating model output as authorized or correct without the gateway. Correction/repair loops are
  not auto-enabled (the guarded semantic-correction experiment added no new correct cases).
- Claims of official BIRD hidden-test performance, enterprise readiness or "100% safe SQL".

## Licenses to verify before any redistribution

Qwen2.5-Coder base model license; Spider (CC BY-SA 4.0 attribution) and BIRD terms, including
database rights. Adapters trained on them may inherit obligations. Training data and databases
are never committed to Git.
