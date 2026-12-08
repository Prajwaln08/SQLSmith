# SQLSmith — Complete Project History, Artifact Preservation, Local/Colab Migration, Repository Refactor, and Deployment Roadmap

**Prepared:** 2026-12-08  
**Repository provided by project owner:** https://github.com/Prajwaln08/SQLSmith.git  
**Current research artifact root (Google Drive mounted in Colab):** `/content/drive/MyDrive/Prajwal/Projects/SQLSmith`  
**Project state:** Milestones A–F research handoffs complete; Milestone G single-file engineering workspace generated, regression testing enabled; **production remains NO-GO**.  
**Intended reader:** The project owner, a future engineering collaborator, and Claude or another coding agent tasked with reorganizing the repository without losing reproducibility.

> **Critical warning — read before using this file:** This document is a map and implementation specification, **not a backup of models or datasets**. Do not delete the >100 GB Google Drive directory on the strength of this Markdown file, a GitHub push, or a DVC pointer. Preserve and verify actual bytes in at least two independent destinations first. Model adapter weights, SQLite databases, archives, original datasets, and some evaluator assets cannot be recreated from this document alone. Also, a successful notebook-level research test is NOT production approval.

## 0. Provenance, confidence, and boundaries

This handoff combines: (1) the SQLSmith conversation's notebook execution reports and quantitative results; (2) direct inspection of available local copies of notebooks `03–12`, `14–35`, the latest `21` revisions, the Milestone G notebook, selected source ZIPs, and draft README files; and (3) public documentation for GitHub large-file handling and DVC storage. Some early notebooks are not available for direct inspection in this environment; details for those are from the user's earlier recorded runs. The project owner's **live GitHub repository contents and exact latest commit could not be fetched** from this environment; the supplied URL is therefore the canonical *requested repository*, not evidence of a verified GitHub tree. The Google Drive directory itself has not been mounted or inventoried here; paths are verified in notebook source and/or reported in Colab outputs, but the full 100+ GB inventory remains **TO BE COLLECTED**.

**Never conflate the following:**
- **Public Spider dev:** 1,034 examples; benchmark used repeatedly and not untouched for future model selection.
- **Public BIRD dev:** 1,534 examples / 11 DBs; evaluated and diagnosed repeatedly; not pristine thereafter.
- **Internal BIRD-training-derived database-disjoint holdout:** 828 questions; first used for Notebook 24. It is distinct from the official BIRD dev and official hidden test. Results are internal SQLite result agreement, NOT official BIRD test execution accuracy.
- **Training-derived internal validation:** Used for checkpoint selection; not an unbiased final holdout.
- **Synthetic SQL/security tests:** Show implemented behavior on fixtures, not enterprise security certification.
- **Colab Qwen GPU smoke:** Model loaded and invoked under Colab GPU; not verification of a real GPU-enabled Docker deployment.

### What to tell a coding agent before it touches anything

1. **Inventory first; change second.** Clone/read the current repository, download or mount the Drive manifests, and compare exact paths and checksums before moving files.
2. Treat original notebooks, evaluation reports, and selected adapters as **immutable research records**. Move by copying with verification, never rename in place and break hash-linked manifests without a migration layer.
3. Preserve the established `SQLSMITH_PROJECT_ROOT` environment-variable contract used by several notebooks; offer a path resolver supporting local, Colab, and container deployments.
4. Do not generate new benchmark scores, infer missing results, or mark any production gate passed.
5. Do not force a 100+ GB download onto a laptop before estimating free disk, storage costs, and retention priorities.

---

## 1. Executive recommendation: what to do now

**Move to local development now.** Use Colab for exceptional GPU-only tasks. A local Mac or Windows laptop without an NVIDIA GPU can still perform ~90% of the next work: refactor Python, build FastAPI, run SQLite tests, design PostgreSQL access controls on an isolated test database, manage Git, build non-GPU containers, write CI, and produce an engineering handoff. Use an NVIDIA GPU VM/workstation later for actual deployment and GPU Docker qualification. Keep the trained V3 adapters; fine-tuning again now is not justified by the evidence.

### Resource-conscious priorities

| Priority | Action | Requires Colab GPU? | Result |
|---|---|---:|---|
| P0 | Preserve critical artifacts and their provenance | No (Drive CPU operations) | Verifiable independent backup |
| P0 | Consolidate canonical code, notebooks, configs, tests, and docs in GitHub | No | Maintainable repository |
| P0 | Preserve selected V3 adapter weights + tokenizer/base-model identifiers | No (copy only) | Recoverable research models |
| P0 | Preserve benchmark gold, splits, hashes, official evaluators and result tables | No | Reproducible claims |
| P1 | Local developer onboarding, fixtures, API and security regression tests | No | Run service without Colab |
| P1 | Source-integrity/attestation tests + CI | No | Continuous verification |
| P1 | Investigate real Docker-enabled GPU host | Separate infrastructure | Close Notebook 32 container gap |
| P2 | Real 7B GPU container, staged authorization and concurrency validation | Yes, but NOT necessarily Colab | Deployment qualification |
| Defer | New LoRA trainings; benchmark reruns; speculative V4 sweeps | Yes | Conserve remaining compute |

**Suggested immediate strategy:** (A) freeze the current state; (B) copy ~essential artifacts plus catalog for everything else; (C) test local synthetic-serving workflow; (D) choose durable external artifact storage; (E) only then discuss deleting/moving the Drive originals. Never delete the only copy of any trained adapter, saved prediction files, or non-recreatable evaluation inputs.

---

## 2. Product vision, end user, and scope

**SQLSmith** is a privacy-first/on-prem-oriented enterprise text-to-SQL copilot. A user asks an authorized natural-language analytical question; an open-weight model (Qwen2.5-Coder 7B or 1.5B with optional QLoRA adapter) receives *only an entitled schema view*, proposes SQL, and a distinct security/execution gateway enforces policy before querying a read-only database. The answer is returned with metadata and an audit event. The model is **not** a database permission system: generated SQL and natural-language instructions are untrusted.

Original commercial contexts: banks, insurers, hospitals and other organizations that cannot send regulated database content to external model APIs. Desired deployment: within an enterprise-controlled network; minimal external dependencies; support for PostgreSQL eventually (prototypes used SQLite); tenant authorization, audit, cost/resource governance, reliability and on-prem inference.

**Research hypothesis:** Can relatively small open-weight models perform useful Text-to-SQL and be packaged with trustworthy security controls?  **Proven outcome:** A significant, reproducible research program, with model and serving candidates, internal performance measurements, and synthetic security tests. **Not established:** production security certification, portability to the target enterprise schemas, controlled GPU Docker serving, production multi-tenancy, or real-time SLAs.

### Proposed request lifecycle

```text
Enterprise UI / internal client
    -> TLS / identity gateway (planned OIDC / enterprise IAM)
    -> authenticates subject / tenant / scopes
    -> permissioned schema & column metadata service (deny-first)
    -> prompt builder: authorized schema + natural-language question
    -> Qwen V3 inference backend (untrusted SQL proposal)
    -> SQL AST policy validator (only supported single read-only query)
    -> tenant + table + column authorization / lineage resolution
    -> database execution gateway (dedicated READ-ONLY role, RLS, timeouts)
    -> bounded/redacted response and structured audit
    -> caller
```

Cross-cutting: metrics, tracing, bounded queues, rate limiting, secrets management, configuration/version hashes, monitoring, operational incident response. These are required design elements; not all have been production-implemented.

---

## 3. Entire project progression — Milestones A through G

### Milestone A — baseline, evaluator, error analysis (`01–06`)

- Initial Qwen2.5-Coder-1.5B-Instruct on Spider first 50: ~48% provisional result-match; 2.51 s mean generation latency in early test (not directly comparable to later full eval).
- Initial diagnostic errors: invalid columns, semantic joins, incorrect aliases, and query validation failures. Example failure classes: `no such column: T2.song_name`, wrong referenced table, unnecessary joins.
- First 50 official augmented Spider evaluator: 1.5B ~42%, 7B ~68%; these are small diagnostic subsets only.
- Full Spider 1.0 dev: 1,034 questions, 20 DBs. Frozen baseline official augmented execution accuracy: **1.5B 42.5%; 7B 73.2%**. Mean generation latency on that run ~1.81/1.90 s, workload/hardware specific.
- Augmented Spider test-suite evaluator revision recorded in project research: `e97acc546ecbee8fa27fa8dbf025ef61493a876c`; scoring flags `--etype exec`, without `--plug_value` and without `--keep_distinct`. Archive reported in Drive: `data/testsuitedatabases.zip`. Preserve evaluator code/revision/flags and predictions for reproducibility.

### Milestone B — train QLoRA adapters (`07–10`)

- Spider supervised training 7,931 examples across 131 DBs; internal val 717 across 15 DBs; Spider dev 1,034 across 20 DBs never used for parameter updates. Supervision is public annotated SQL, not teacher-model distillation.
- Notebook 07 created `data/processed/sft_v1/train_chat.jsonl`, `val_chat.jsonl`, `dataset_manifest.json` (verify exact folder from actual notebook 07). Frozen original train SHA-256: `8d616419aebed7ddaf55f1ae02331ea041c76f34b732219ed7ba37493cc504ba`.
- 1.5B QLoRA V1 selected result **59.38% Spider dev**; 7B QLoRA V1 **75.15% Spider dev**.
- On 7B, T4 smoke first, then 200-step main run; checkpoints under `models/qlora_7b_sft_v1/main_200/final_adapter/`. 1.5B adapter under `models/qlora_1p5b_sft_v1/final_adapter/`.
- Practical fixes from training: `bitsandbytes` version issues, Trainer keyword compatibility, and the `element 0 of tensors does not require grad` error fixed using **non-reentrant gradient checkpointing** and avoiding competing Trainer checkpointing configurations.

### Milestone C — schema linking, SQL validity, correction and transfer (`11–17`)

- Per-example Spider analysis: 1.5B V1 fixed 237 cases, regressed 62, net +175; database-cluster bootstrap +12.49 to +22.29 pp. 7B V1 fixed 83 and regressed 63; net +20; confidence interval crossed zero. Interpret the 7B V1 increase cautiously.
- Deterministic schema linking all-gold-table recall: Top-1 45.74%, Top-3 94.58%, Top-5 99.42%. A selection aid, not equivalent to SQL correctness.
- SQL validation: observed many valid-but-wrong queries; syntactic/structural validity not a semantic guarantee.
- One-shot repair on invalid SQL: 1.5B improved to **61.90%** and 7B to **76.69%** on Spider dev; these are **model + repair** results, not bare checkpoint scores.
- Semantic-error detector had low recall and appreciable false positives; guarded semantic correction experiment added no new correct cases under the tested policy. Do not auto-enable high-risk correction.
- BIRD dev (1,534 / 11 DB) external transfer: **1.5B base 21.97%, V1 26.21%; 7B base 51.43%, V1 48.83%**. The 7B fine-tuned model regressed in transfer.
- Notebook 17 audits Spider/BIRD prompt/data mismatches. One BIRD evaluator reconciliation issue was noted: per-question 1.5B base 335/1,534 (21.84%) versus aggregate ~337/1,534 (21.97%). Preserve both source outputs; don't silently “correct” a historic report.
- Naming caveat: an early draft `15_BIRD_Dataset_Preparation.ipynb` was superseded; the canonical Notebook 15 task was **Controlled Semantic Correction**. Check the actual Git tree before moving or labeling files. Do not mistake the draft for the accepted Notebook 15.

### Milestone D — V2 audit, V3 mixed-domain training, internal holdout (`18–24`)

**V2:** One-epoch checkpoint-selected models, 1.5B best checkpoint step 246 of 982 (val loss 0.21464); 7B best step 369 of 491 (val loss 0.09636). Another epoch was not automatically justified. Results:

| Benchmark | 1.5B base | 1.5B V1 | 1.5B V2 | 7B base | 7B V1 | 7B V2 |
|---|---:|---:|---:|---:|---:|---:|
| Spider dev official execution % | 42.50 | 59.38 | 60.90 | 73.20 | 75.15 | 74.80 |
| BIRD dev official execution % (reported) | 21.97 | 26.21 | 25.10 | 51.43 | 48.83 | 48.57 |

**V3 design and provenance:** BIRD filtered training source `birdsql/bird23-train-filtered` returned 6,601 rows; 2 unusable, 2 cross-data overlaps excluded, giving **6,597** candidate records across **69** training DBs. Frozen DB-disjoint allocation: 4,841 training, 928 internal validation, 828 internal holdout. Spider training stayed at 7,931/717. All 69 SQLite databases were eventually verified from official nested `train.zip` -> `train/train_databases.zip`, ignoring macOS `__MACOSX` and `._*` metadata. Filtered annotations and database permissions/license review were an explicit gate; Notebook 22 later reported `APPROVED_EXPORT` and 0 gates, but this report is not independent legal review. Preserve license record and source revision.

**V3 recipes:**
- `V3-02`: Qwen 7B / natural Spider+BIRD mixture, 400-step controlled pilot.
- `V3-04`: Qwen 7B / balanced Spider+BIRD mixture, 400 steps.
- `V3-03`: Qwen 1.5B / natural mixture, 400 steps.
- Each had smoke-10 and main-400 runs; models were selected using frozen validation, never internal holdout gold.

**V3 internal held-out BIRD-training-derived agreement (828 questions, SQLite result agreement):**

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

Note: Nine gold SQL errors were reported per run. Do not present raw correct count/828 as official BIRD evaluation accuracy, and preserve the scorer's exact policy and any treatment of gold errors.

Paired DB-cluster bootstrap intervals: 7B V3 natural vs 7B base **+1.69 pp**, 95% CI **[-0.70,+4.13]**, **not statistically decisive**; 1.5B V3 natural vs base **+6.16 pp**, 95% CI **[+1.99,+10.67]**, stronger internal-holdout evidence. Repeated use of the holdout for decisions can reduce its independence for subsequent experiments.

**Selected research candidates:** Primary `7b_v3_natural` (`V3-02/main_400/best_adapter`); secondary `1.5b_v3_natural` (`V3-03/main_400/best_adapter`); 7B base retained as a comparator/rollback reference.

### Milestone E — serving prototype, reliability, packaging, handoff (`25–30`)

- N25 serving benchmark, Tesla T4 frozen 32-question workload:
  - 7B V3 natural: p50 ~6.365 s; p95 ~10.076 s; ~7.97 generated tok/s; peak allocated VRAM ~6.586 GiB.
  - 1.5B V3 natural: p50 ~6.608 s; p95 ~13.260 s; ~8.08 tok/s; peak allocated VRAM ~1.489 GiB.
  - Latency, throughput and GPU memory are measured under specific batch/decoding/device conditions. Do not generalize to deployment SLAs.
- N26: FastAPI research gateway with `/health`, `/v1/validate`, `/v1/execute`; read-only SQLite and syntactic/AST validation, synthetic authentication, audit. `/v1/generate` deliberately returned 501 pending real model wiring.
- N27: Real Qwen 7B and 1.5B V3 end-to-end inference integrated with synthetic SQLite gateway, 3/3 safe requests succeeded for each; negative auth/unsafe tests rejected; p50 E2E ~1.102 s (7B) and ~4.753 s (1.5B) on those tiny workloads. CPU mock p50 ~0.040 s. These numbers are **not** equivalent to N25's different workload.
- N28: synthetic gateway hardening, 10 curated unsafe SQL cases blocked, 8/8 matrix tests, four synthetic load settings. Research only.
- N29: CPU synthetic container gateway + metrics verified; real Qwen 7B queued capacity separately measured in Colab at client concurrency 1/2/4, **serialized on a single T4**. No real model inside Docker yet.
- N30: evidence-based handoff: 10/10 research evidence checks, no missing files; `RESEARCH_HANDOFF_READY` and `PRODUCTION_NO_GO`, nine open categories.

### Milestone F — architecture, entitlement tests, acceptance (`31–35`)

- N31: documented 9/9 open control categories; 15 STRIDE threat scenarios; 11 acceptance tests specified and 0 executed in that notebook. Architecture design, not certification.
- N32: Qwen 7B Colab GPU smoke passed; GPU Docker host smoke **not** verified because user was in Colab without Docker daemon. Final research JSON: `adapter_verified=true`, `colab_gpu_smoke_recorded=true`, `docker_gpu_host_evidence_valid=false`, `production_approved=false`. Source ZIP SHA-256 `44c54b2af6251ac2de30b41bcffb063d290bbfbb77dbb2aac639e4f23eb4c06f` (verify bytes on transfer).
- N33: synthetic multi-tenant SQLite execution gateway; 7/7 research checks, 5 positive queries, 10 authorization cases, 12 unsafe statements blocked.
- N34: 8/8 research checks, 20 adversarial cases, 8 resource cases, 64 concurrent tenant-isolation checks. Synthetic load data:

| Workers | Requests | Accepted | Overloaded | p95 ms* | Accepted RPS |
|---|---:|---:|---:|---:|---:|
| 1 | 24 | 24 | 0 | 47.477 | 21.285 |
| 2 | 24 | 24 | 0 | 48.399 | 41.487 |
| 4 | 24 | 2 | 22 | 0.004 | 40.747 |
| 8 | 24 | 2 | 22 | 0.027 | 40.529 |

  *The near-zero p95 values at 4/8 workers mainly reflect fast rejected responses, NOT successful execution latency. Total response RPS around 489 at high load is dominated by overload rejections.*
- N35: 6/6 upstream consistency checks, 0 missing required research evidence; `MILESTONE_F_RESEARCH_HANDOFF_READY`, **`PRODUCTION_NO_GO`**, 9 open controls; Qwen Colab GPU verified, Docker GPU host unverified.

### Milestone G — single-file Colab engineering workspace

`G_SQLSmith_Single_File_Milestone.ipynb` embeds a source ZIP, writes a scaffolded serving workspace, verifies research source/model provenance, and builds an engineering handoff. Initial status `ENGINEERING_WORKSPACE_GENERATED_PRODUCTION_GATED`; after changing optional testing setting, final user output `Research gateway tests: True`. This boolean alone does not establish the full test names/counts: inspect exported JSON/logs. GPU Docker not verified; 9 production categories remain open. **Milestone G is a packaging/workspace exercise, not a completed production implementation.**

---

## 4. Notebook index: canonical lineage and preservation rules

Keep **all working notebooks in chronological order**. Do not silently overwrite or simplify history. Proposed canonical names (compare against Git; missing names marked `verify`):

| Notebook | Purpose | Canonical role |
|---|---|---|
| 01 | Initial 1.5B Spider baseline | preserve raw notebook (verify exact filename) |
| 02 | Spider error diagnosis | preserve raw notebook (verify exact filename) |
| 03 | First 50 official Spider evaluation | historical subset |
| 04 | Qwen 7B baseline | historical subset |
| 05 | Milestone A report | historical |
| 06 | Full 1,034 Spider baseline | official evaluator reference |
| 07 | SFT dataset preparation | original immutable Spider train/val manifest |
| 08 | QLoRA 1.5B V1 | V1 training |
| 09 | QLoRA 7B V1 | V1 training |
| 10 | SFT comparative evaluation | benchmark audit |
| 11 | Paired SFT error analysis | paired regressions / confidence intervals |
| 12 | Schema linking and validation | SQL validity |
| 13 | Controlled invalid SQL repair | verify exact filename in repo |
| 14 | Semantic error analysis | detector limitations |
| 15 | Controlled semantic correction | **canonical; don't substitute old BIRD prep draft** |
| 16 | Independent BIRD dev benchmark | observed transfer |
| 17 | Cross-benchmark training audit | fixed revision preferred; archive earlier revisions |
| 18 | SFT V2 training | model selection and token truncation |
| 19 | SFT V2 Spider/BIRD comparison | official comparative scoring |
| 20 | Generalization audit and V3 design | research decisions |
| 21 | BIRD provenance/holdout design | **v1.5** latest authored; archive v1.0–v1.4; enforce real license review |
| 22 | Frozen V3 data/prompt recipes | 4 exported artifacts + manifests |
| 23 | QLoRA V3 training | six smoke/main runs, three selected main adapters |
| 24 | Frozen internal holdout | scorer, all nine predictions, score tables |
| 25 | Model selection/serving benchmark | latency, VRAM, guardrail report |
| 26 | FastAPI + read-only SQL execution | gateway + source ZIP |
| 27 | Real end-to-end Qwen inference | CPU mock + 7B/1.5B GPU |
| 28 | Serving hardening | rate/concurrency/tenant synthetic test |
| 29 | Container/observability/GPU queue test | container source + Colab capacity |
| 30 | Research engineering handoff | 10/10 evidence |
| 31 | Architecture/STRIDE threat model | mapped controls |
| 32 | GPU container design + Colab smoke | Docker-host test still pending |
| 33 | Tenant/table/column authorization | synthetic SQLite gateway |
| 34 | Adversarial/reliability/concurrency | synthetic metrics |
| 35 | Milestone F acceptance | formal research handoff NO-GO |
| G | Single-file Milestone G workspace | embedded source + optional regressions |

**Preserve notebook outputs selectively:** finished charts/report tables are useful; scrub embedded secrets, tokens, personal data or huge base64 payloads before committing to GitHub. Keep unmodified archival notebooks in durable storage and create cleaned versions for public Git. Notebook 17 and 21 revision histories are informative because fixes addressed CPU-only helper initialization, nested ZIPs and license gates.

---

## 5. Google Drive inventory: known paths and artifact preservation priority

### 5.1 Root mapping

Colab original:

```text
/content/drive/MyDrive/Prajwal/Projects/SQLSmith/
  data/
  models/
  results/
  serving/
  (other files — inventory needed)
```

Suggested portable URI convention:

```text
SQLSMITH_PROJECT_ROOT=/home/<user>/work/SQLSmith          # code root
SQLSMITH_ARTIFACT_ROOT=/mnt/sqlsmith-artifacts             # local/external durable root
SQLSMITH_MODEL_ROOT=$SQLSMITH_ARTIFACT_ROOT/models
SQLSMITH_DATA_ROOT=$SQLSMITH_ARTIFACT_ROOT/data
SQLSMITH_RESULTS_ROOT=$SQLSMITH_ARTIFACT_ROOT/results
```

**Important compatibility decision:** Existing notebooks often assume `ROOT/ data`, `ROOT/models`, `ROOT/results`. Keep compatible symlinks, a configurable project-root resolver, or a `legacy_path_adapter.py` while refactoring. Never change immutable manifest paths without tracking path remapping and verifying hashes. Avoid Windows symlink requirements by allowing the resolver to map logical artifact paths to absolute configured directories.

### 5.2 Critical data (`data/`)

| Known path relative to SQLSmith | Why it matters | Preserve? |
|---|---|---|
| `data/processed/sft_v1/train_chat.jsonl`, `val_chat.jsonl`, `dataset_manifest.json` | Original Spider training/provenance | **YES / P0** |
| `data/testsuitedatabases.zip` | Official augmented Spider test-suite DB assets | **YES or proven reacquisition / P0** |
| `data/bird_train/train.zip` | Original BIRD training archive; observed 8.31 GiB | **YES until independent validated replacement** |
| `data/bird_train_candidate/databases/` | Extracted verified 69 BIRD SQLite DBs | **YES until archive tested / P0** |
| `data/bird_train_candidate/raw/` | Raw normalized BIRD annotations / source snapshot | **YES / P0** |
| `data/processed/sft_v3_candidate/` | Frozen V3 source, train/val and holdout inputs | **YES / P0** |
| `data/processed/sft_v3_candidate/INTERNAL_HOLDOUT_NOT_FOR_TRAINING/` | **Sealed holdout gold**; restrict access | **YES / P0, segregate** |
| `data/processed/sft_v3_recipes/natural_train_chat.jsonl` | V3 training input | **YES / P0** |
| `data/processed/sft_v3_recipes/natural_val_chat.jsonl` | V3 validation | **YES / P0** |
| `data/processed/sft_v3_recipes/balanced_train_chat.jsonl` | V3 balanced experiment | **YES / P0** |
| `data/processed/sft_v3_recipes/balanced_val_chat.jsonl` | V3 matched validation | **YES / P0** |
| Original downloaded Spider/BIRD sources and test-suite evaluator commit | Reproducibility and licensing | Catalog + retain until reacquisition verified |

**Dataset licensing:** Save `results/milestone_D/v3_data_provenance/21_license_review.json` and all original source-license notices. A boolean `APPROVED_EXPORT` or `LICENSE_REVIEW_ACK=True` in a notebook is **not a substitute for proper license and database-rights review**; double-check attribution, permitted usage, share-alike and redistribution restrictions before making a public download or commercial release. Do not upload copyrighted third-party full database archives to GitHub without permission.

### 5.3 Model weights and tokenizer/configuration (`models/`)

| Relative folder | Purpose | Backup priority |
|---|---|---|
| `models/sft_v3/V3-02/main_400/best_adapter/` | **Primary 7B V3 natural adapter** | **P0** |
| `models/sft_v3/V3-03/main_400/best_adapter/` | **Secondary 1.5B V3 natural** | **P0** |
| `models/sft_v3/V3-04/main_400/best_adapter/` | 7B balanced comparator | **P0** |
| `models/sft_v2/7b/epoch1/best_adapter/` | V2 research comparator | P1 |
| `models/sft_v2/1.5b/epoch1/best_adapter/` | V2 research comparator | P1 |
| `models/qlora_7b_sft_v1/main_200/final_adapter/` | V1 7B historical adapter | P1 |
| `models/qlora_1p5b_sft_v1/final_adapter/` | V1 1.5B historical adapter | P1 |
| all `smoke_10` and intermediate `checkpoint-*` | diagnostic/restart provenance | P2 unless unique or unrecoverable |

**A LoRA adapter is not the full model**. Record base model (`Qwen/Qwen2.5-Coder-7B-Instruct` or `Qwen/Qwen2.5-Coder-1.5B-Instruct`), exact base revision/license, tokenizer/revision, PEFT/Transformers/quantization configuration, adapter SHA-256, prompt template, and decoding defaults. Verify whether the original base revision still exists and can be downloaded independently. Back up adapters, not dozens of redundant base-model caches unless offline deployment requires a licensed local base-weight mirror.

Observed provenance hashes (these identify research artifacts but do not replace verifying the bytes):

```text
7B V3 adapter (as reported by Notebook 27):
  6a1d48823b61def08c5f3c2ab012311862e4e001022399957737d3bc5c893958
7B V3 training report:
  a2fedd3a8e68eb5e0cb7b4562916e6c5c9c6a4e9764b5be5357e80d0e579a2f5
1.5B V3 adapter:
  5056ba1e9866db0186393c4716992dcb69c040e842a74224ea4aabeb8cd91339
1.5B V3 training report:
  d507435354b85c04693c73e4d4186d0cb8377032330ae90657ca3ef2ece055d6
N32 source-package SHA256:
  44c54b2af6251ac2de30b41bcffb063d290bbfbb77dbb2aac639e4f23eb4c06f
```

Check whether the adapter hash refers specifically to `adapter_model.safetensors` (not an aggregate directory digest); the N23/N25 saved reports are the source of truth. Never mark a backup valid solely because a copied *path* exists.

### 5.4 Evaluation and milestone reports (`results/`)

Preserve the complete **report, manifest, scored predictions, configs and checkpoint metadata** for any result you plan to claim. Do not throw away raw predictions merely because summary CSVs exist: paired analyses require aligned per-example predictions.

| Source path prefix | Essential contents |
|---|---|
| `results/milestone_A/`, `milestone_B/official_eval/` | Baselines, Spider official predictions/scoring, evaluation protocol |
| `results/milestone_C/` | Error analysis, schema validation, repair, BIRD independent benchmark, audit |
| `results/milestone_D/sft_v3_design/` | V3 hypotheses, baseline and experiment matrix |
| `results/milestone_D/v3_data_provenance/` | N21 frozen splits, database ledger, license review, source hashes |
| `results/milestone_D/sft_v3_recipes/` | N22 approved recipe manifest, exact input SHA-256 |
| `results/milestone_D/sft_v3_training/V3-02/main_400/` | 7B selected training report and frozen config |
| `results/milestone_D/sft_v3_training/V3-03/main_400/` | 1.5B training report |
| `results/milestone_D/sft_v3_training/V3-04/main_400/` | balanced 7B training report |
| `results/milestone_D/sft_v3_holdout_evaluation/` | N24 sealed score audit, nine run predictions, internal agreement & confidence intervals |
| `results/milestone_E/n25_deployment_readiness/` | 7B/1.5B latency VRAM model registry, guardrails |
| `results/milestone_E/n26_serving/` | security/API research test reports, source |
| `results/milestone_E/n27_end_to_end_serving/` | cpu_test/7b, gpu_test/7b, gpu_test/1.5b logs/provenance |
| `results/milestone_E/n28_reliability_hardening/` | synthetic security and overload controls |
| `results/milestone_E/n29_container_observability_gpu_capacity/` | container source summary, real GPU queued capacity research |
| `results/milestone_E/n30_production_qualification/` | formal research handoff and nine control matrix |
| `results/milestone_F/n31_architecture_threat_model/` | STRIDE, acceptance-test specs |
| `results/milestone_F/n32_gpu_container/` | Qwen Colab smoke, Docker evidence gate, source hash |
| `results/milestone_F/n33_entitlement_gateway/` | synthetic multi-tenant authorization |
| `results/milestone_F/n34_reliability_security_qualification/` | adversarial cases, load/overload data |
| `results/milestone_F/n35_deployment_acceptance_handoff/` | 6/6 evidence consistency, formal F no-go ZIP |
| `results/milestone_G/single_file_handoff/` | scaffolded service, gateway optional regression evidence, source ZIP |

### 5.5 Developer source ZIPs (`serving/` and notebook-generated)

Preserve ZIPs from N26, N28, N29, N32 and the G embedded source package, but **do not treat separate experimental source packages as a unified production application**. Compare versions and choose a reviewed canonical set. There are at least these locally available source package names:

```text
26_SQLSmith_Serving_API_Research_Prototype.zip
28_SQLSmith_Hardening_Source_Research.zip
29_SQLSmith_Container_Observability_Source.zip
32_SQLSmith_GPU_Container_Source.zip
```

The accepted refactor should produce maintainable Python modules and a compatibility/import test, not just unzip each historical snapshot into parallel conflicting `serving/` directories.

---

## 6. The 100+ GB problem: retention, backups, and safe Drive deletion

### 6.1 DO NOT put everything in one ZIP or in Git

A >100 GB single archive is not an ideal long-term artifact: fragile partial transfers, costly corruption recovery, no incremental sync, long hash/check cycles, and difficult selective restore. A single **manifest Markdown** is fine; the binary content needs separately managed storage. GitHub is primarily for code and small metadata; Git LFS has separate storage/bandwidth costs and is usually inappropriate for large raw dataset corpora. DVC stores metadata pointers in Git and payloads in a remote such as GCS, S3, SSH/NAS, or even Drive during transition. See official docs at the end.

### 6.2 Recommended two-layer backup

**Layer 1, active artifact registry** (immutable, versioned): one portable medium-capacity backup target (external SSD/NAS) **and** one cloud object store or other independent off-device backup. Prefer GCS/S3-compatible storage or institution-approved storage with lifecycle/retention and IAM. If using GCP for deployment, GCS is operationally convenient but compare actual storage/egress costs. Do not place regulated/private data on personal unapproved cloud services.

**Layer 2, reproducibility metadata:** GitHub `docs/`, `notebooks/`, `configs/`, `artifacts/manifests/`, checksums, DVC pointer files, evaluator revisions, model configs, and a restore guide. This must be enough to locate and validate Layer 1, but cannot regenerate missing LoRA weights if their only copy is deleted.

### 6.3 Storage tiers and what can be pruned

| Tier | Examples | Action before Drive deletion |
|---|---|---|
| **Tier 0 — irreplaceable** | V3 best adapters, N23 reports, N21/N22 frozen manifests, N24 per-example predictions and gold, selected model registry, source snapshots and approvals | Copy to TWO destinations; verify full SHA and restore |
| **Tier 1 — essential replay** | Spider/BIRD exact sources+DBs, evaluator versions, V1/V2 adapters, full inference configs, tests | Copy and hash; or demonstrate legally allowed deterministic reacquisition with exact revision and verified checksums |
| **Tier 2 — history** | Intermediate training checkpoints, smoke logs, multiple package builds, unselected artifacts | Decide retention case-by-case; save important restart points and complete manifest |
| **Tier 3 — regenerable** | Hugging Face download caches, temporary extracted duplicates, notebook runtime caches, obsolete duplicate ZIPs | Delete only after identifying source/revision and verifying main backup, not from the original Drive during initial inventory |

**Do not claim that 100+ GB can safely shrink to a particular number yet:** exact size allocation has not been inventoried. N21 original archive was observed at 8.31 GiB in a Colab run, but extracted DBs, cached base weights, checkpoints, and duplicates may account for far more.

### 6.4 Inventory Drive first (CPU-only; metadata scan)

Run once in Colab, preferably using CPU, after mounting Drive. This does **not** hash or copy 100+ GB:

```python
from pathlib import Path
import csv, datetime, json

root = Path("/content/drive/MyDrive/Prajwal/Projects/SQLSmith")
out = root / "results" / "migration_audit"
out.mkdir(parents=True, exist_ok=True)
rows = []
for p in root.rglob("*"):
    if not p.is_file():
        continue
    st = p.stat()
    rows.append(
        {
            "relative_path": str(p.relative_to(root)),
            "bytes": st.st_size,
            "modified_utc": datetime.datetime.fromtimestamp(
                st.st_mtime, datetime.timezone.utc
            ).isoformat(),
            "suffix": p.suffix.lower(),
        }
    )
rows.sort(key=lambda r: r["bytes"], reverse=True)
with (out / "all_drive_files.csv").open("w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(
        f,
        fieldnames=rows[0].keys() if rows else ["relative_path", "bytes", "modified_utc", "suffix"],
    )
    w.writeheader()
    w.writerows(rows)
print("files:", len(rows), "size GiB:", round(sum(x["bytes"] for x in rows) / 1024**3, 2))
print("largest files:")
for r in rows[:30]:
    print(round(r["bytes"] / 1024**3, 3), "GiB", r["relative_path"])
```

**Risk:** This scan may be slow with thousands of tiny files on mounted Drive; it uses no GPU. Copy the CSV to the local repository `artifacts/manifests/` after screening for sensitive names. The manifest includes the newly generated inventory itself on reruns; record when captured.

### 6.5 Full checksums of critical files (CPU-only, potentially long I/O)

```python
from pathlib import Path
import hashlib, csv

root = Path("/content/drive/MyDrive/Prajwal/Projects/SQLSmith")
manifest = root / "results/migration_audit/critical_sha256.csv"
patterns = [
    "models/sft_v3/**/best_adapter/*",
    "results/milestone_D/sft_v3_training/**/23_sft_v3_training_report.json",
    "results/milestone_D/sft_v3_holdout_evaluation/**/*.json",
    "results/milestone_D/v3_data_provenance/*.json",
    "results/milestone_D/sft_v3_recipes/*.json",
    "data/processed/sft_v3_recipes/*.jsonl",
    "data/processed/sft_v3_candidate/**/*.jsonl",
]
files = sorted({p for pat in patterns for p in root.glob(pat) if p.is_file()})


def sha256(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for block in iter(lambda: f.read(8 * 1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


with manifest.open("w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["relative_path", "size_bytes", "sha256"])
    for p in files:
        w.writerow([str(p.relative_to(root)), p.stat().st_size, sha256(p)])
print("hashed", len(files), "critical files:", manifest)
```

Make a **separate** full manifest for all >100 GB only if needed; this is disk/Drive I/O heavy but consumes no Colab GPU credits. The critical sample does **not** cover every dependency; use section 5 and the discovered inventory for the final delete decision.

### 6.6 Copy to local/external drive or object storage

**Option A — easiest for local first:** use Google Drive desktop or an approved file transfer to copy `SQLSmith` into an external SSD/NAS `sqlsmith-artifacts/original-drive-snapshot/` without altering source. Recheck file counts, total bytes, then hash critical artifacts **on both ends**.

**Option B — reproducible Linux/macOS CLI:** use `rclone` to copy from a configured Google Drive remote to a separate path. Example (remote name is hypothetical; create with `rclone config`):

```bash
# READ-ONLY source operation: copy, not move/sync/delete.
rclone copy "gdrive:MyDrive/Prajwal/Projects/SQLSmith" \
  "/Volumes/SQLSMITH_BACKUP/SQLSmith" \
  --progress --transfers 4 --checkers 8 --log-file sqlsmith_rclone_copy.log

# Compare source/destination; on Google Drive, hashes may be unavailable
# or not directly comparable for some types, so also verify critical SHA-256 manually.
rclone check "gdrive:MyDrive/Prajwal/Projects/SQLSmith" \
  "/Volumes/SQLSMITH_BACKUP/SQLSmith" \
  --size-only --one-way --log-file sqlsmith_rclone_check.log
```

The remote's exact prefix may be `gdrive:Prajwal/...` rather than `gdrive:MyDrive/...` depending on rclone configuration; inspect `rclone lsd gdrive:` first. Avoid `rclone sync` in early migration because it can delete destination files. Drive/Colab APIs have quotas and file limits. `--size-only` proves sizes, **not cryptographic identity**; hash important files using local `sha256sum`/`shasum -a 256` and compare to the Drive manifest.

**Option C — DVC for ongoing experiments:** after making a verified independent backup and identifying required artifact folders, initialize DVC in the code repo, set a durable GCS/S3/SSH remote (not Drive as the only remote), then track selected data/model directories via DVC pointer files. DVC references do **not** contain data bytes. Run `dvc push`, restore to a clean second clone with `dvc pull`, verify SHA hashes, and only then consider Drive removal. Don't blindly `dvc add` all 100+ GB without cost/storage planning.

```bash
# Example only. Run at a real local repository with adequate disk space.
python -m pip install 'dvc[gs]'
dvc init
# Configure a bucket YOU own and are authorized to use:
dvc remote add -d artifactstore gs://YOUR-APPROVED-BUCKET/sqlsmith
# Stage only selected approved assets, not the whole original archive.
dvc add artifacts/external/models/sft_v3
# Commit DVC pointers and metadata, then push actual bytes to remote.
git add .dvc .gitignore artifacts/external/models/sft_v3.dvc
git commit -m "chore: add versioned model artifact pointers"
dvc push
```

This code sample assumes you copied a staging directory into the DVC workspace. Real project layout should keep the huge payload outside Git and may prefer `dvc import-url` or a storage manifest instead of duplicating data locally.

### 6.7 **Deletion gate** — do not remove Drive until all are true

- [ ] Live Git clone and all notebooks/backed-up sources are independently available.
- [ ] Complete all-file inventory is saved **outside** Drive.
- [ ] Tier 0 artifact bytes (including all three selected main V3 adapters) exist on **two** independent destinations.
- [ ] Dataset source snapshots, licenses, 69 BIRD DBs or valid archives, and the sealed holdout have verified restore paths.
- [ ] At least one **cold restore test** on a new machine/directory reproduces adapter file hashes and executes a safe synthetic local inference/SQL gateway test (GPU inference when appropriate).
- [ ] Evaluator revision/flags and paired prediction files exist off Drive.
- [ ] Large artifacts are encrypted / access-controlled according to their data classification.
- [ ] Storage permissions, billing limits, lifecycle and backup retention policies are documented.
- [ ] The chosen new storage URI is referenced from a versioned manifest, not hardcoded Colab Drive paths.
- [ ] The source folder is placed into a defined retention period or renamed to archival status first; deletions occur only after explicitly documented owner approval.

**If even one is false, do not delete the original Drive folder.**

---

## 7. Local development setup from scratch (Mac, Windows, Linux)

### 7.1 Hardware reality

A laptop without NVIDIA CUDA does not need to run Qwen 7B to develop the API/security system. Use a deterministic mock/fixture for day-to-day work. Qwen 7B needs appropriate GPU memory and serving software; the earlier T4 4-bit quantized runs fit on a 15 GiB device under constrained batch/sequence settings, but Docker capacity, simultaneous sessions, and different serving backends remain unvalidated. Native Apple Silicon/MPS and Windows/WSL paths are **future optional experiments**, not guaranteed compatibility of the Colab bitsandbytes 4-bit setup.

### 7.2 Install developer tools

- Git (and optionally Git LFS, only if necessary for small selected binaries).
- Python **3.11 preferred as a target to test**, not claimed verified for old notebooks. The notebooks previously ran in changing Colab package environments; pin fresh local application dependencies from actual tests.
- `uv` or `python -m venv` for environments.
- VS Code or another IDE; extensions for Python, notebook, Docker.
- Docker Desktop on a supported laptop for **CPU API/synthetic gateway tests**, not NVIDIA GPU serving on an unsupported Mac.
- SQLite available via stdlib; PostgreSQL optional in a local container for a **synthetic test DB only**.

```bash
# macOS / Linux
mkdir -p ~/work
cd ~/work
git clone https://github.com/Prajwaln08/SQLSmith.git
cd SQLSmith
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
# After Claude generates a reviewed pyproject.toml:
pip install -e '.[dev]'
pytest -q
```

```powershell
# Windows PowerShell; requires installed Python and Git
mkdir $HOME\work -Force
cd $HOME\work
git clone https://github.com/Prajwaln08/SQLSmith.git
cd SQLSmith
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
# After pyproject.toml exists and is reviewed:
pip install -e ".[dev]"
pytest -q
```

**The repository may not yet contain `pyproject.toml`, so those final install/test commands are acceptance targets for Claude to implement, not guaranteed to run in today's Git tree.**

### 7.3 Local `.env` / environment profile (do not commit secrets)

```dotenv
SQLSMITH_ENV=local
SQLSMITH_BACKEND=mock
SQLSMITH_PROJECT_ROOT=/absolute/path/to/SQLSmith
SQLSMITH_ARTIFACT_ROOT=/absolute/path/to/sqlsmith-artifacts
SQLSMITH_MODEL_ID=Qwen/Qwen2.5-Coder-7B-Instruct
SQLSMITH_ADAPTER_REL=models/sft_v3/V3-02/main_400/best_adapter
SQLSMITH_DATABASE_BACKEND=sqlite_fixture
SQLSMITH_SQL_POLICY=readonly_select
SQLSMITH_LOG_LEVEL=INFO
SQLSMITH_ENABLE_PUBLIC_LISTENER=false
SQLSMITH_PRODUCTION_APPROVED=false
```

No real API keys or private storage tokens in committed `.env`. A `.env.example` may contain obvious placeholders. Authentication for local prototype can use a test key; replace with OIDC and stronger identity controls before enterprise deployment. Bind local API to `127.0.0.1` only.

### 7.4 Proposed project directory tree

```text
SQLSmith/
├── README.md
├── pyproject.toml                   # pinned/reproducible Python project
├── uv.lock                          # or requirements lockfile
├── .gitignore
├── .env.example
├── LICENSE                         # own code license; distinguish third-party data/model
├── docs/
│   ├── 00_PROJECT_OVERVIEW.md
│   ├── 01_RESEARCH_HISTORY_A_TO_G.md
│   ├── 02_ARTIFACTS_AND_PROVENANCE.md
│   ├── 03_LOCAL_DEVELOPMENT.md
│   ├── 04_COLAB_GPU_RUNBOOK.md
│   ├── 05_SYSTEM_ARCHITECTURE.md
│   ├── 06_SECURITY_THREAT_MODEL.md
│   ├── 07_EVALUATION_METHODS_AND_CAVEATS.md
│   ├── 08_DEPLOYMENT_GATES_AND_OPERATIONS.md
│   ├── 09_MIGRATION_AND_DISASTER_RECOVERY.md
│   ├── 10_SKILLS_AND_CONTRIBUTIONS.md
│   └── decisions/ADR-*.md
├── notebooks/
│   ├── 01_*.ipynb ... 35_*.ipynb
│   ├── G_SQLSmith_Single_File_Milestone.ipynb
│   └── archive/                     # fixed revisions, never discard provenance
├── src/sqlsmith/
│   ├── __init__.py
│   ├── config.py                     # explicit artifact resolver
│   ├── api/
│   │   ├── app.py
│   │   ├── contracts.py
│   │   └── dependencies.py
│   ├── inference/
│   │   ├── interfaces.py
│   │   ├── mock_backend.py
│   │   ├── qwen_peft_backend.py
│   │   └── prompt_builder.py
│   ├── catalog/
│   │   └── entitled_schema.py
│   ├── security/
│   │   ├── identity.py
│   │   ├── policy.py
│   │   ├── sql_ast.py
│   │   └── entitlements.py
│   ├── execution/
│   │   ├── sqlite_readonly.py
│   │   ├── postgres_readonly.py      # future/staging only until qualified
│   │   └── budgets.py
│   ├── observability/
│   │   ├── audit.py
│   │   └── metrics.py
│   └── artifacts/
│       ├── registry.py
│       ├── verify.py
│       └── legacy_paths.py
├── tests/
│   ├── unit/
│   ├── integration/                 # synthetic SQLite fixtures
│   ├── security/
│   ├── contracts/
│   └── performance/                  # opt-in; not part of routine CI
├── fixtures/
│   ├── synthetic_tenant_a.sqlite    # generated; only synthetic data
│   ├── synthetic_tenant_b.sqlite
│   └── questions.jsonl
├── configs/
│   ├── model_registry.yaml
│   ├── sql_policy.yaml
│   ├── experiment_registry.yaml
│   └── environments/{local,colab,staging}.yaml
├── artifacts/
│   ├── manifests/                   # small, version-controlled metadata
│   ├── checksums/
│   └── README.md                     # no 100GB content in Git
├── scripts/
│   ├── inventory_drive.py
│   ├── backup_artifacts.py
│   ├── verify_artifacts.py
│   ├── smoke_local.py
│   ├── export_research_summary.py
│   └── restore_check.py
├── serving/legacy/                    # original N26/N28/N29/N32 source snapshots
├── deployment/
│   ├── docker/
│   │   ├── Dockerfile.cpu
│   │   ├── Dockerfile.gpu
│   │   └── compose.local.yaml
│   ├── k8s/                          # future, only if chosen
│   └── ops/
├── .github/workflows/{lint,test,security}.yaml
└── results/                          # NOT tracked wholesale by Git
```

**No Git commits with actual model weights, DB archives, proprietary/regulated records, Hugging Face tokens, `.env`, or exported secret audit events.** Initial Git layout should commit only safe code/docs/config/test fixtures. Keep all original Drive research paths in a machine-readable migration map and an archived read-only directory.

### 7.5 Portable artifact resolver contract

```python
from pathlib import Path
import os


def artifact_path(relative: str) -> Path:
    base = Path(os.environ["SQLSMITH_ARTIFACT_ROOT"]).expanduser().resolve()
    rel = Path(relative)
    if rel.is_absolute() or ".." in rel.parts:
        raise ValueError("Artifact path must be a safe relative path")
    candidate = (base / rel).resolve()
    if not candidate.is_relative_to(base):
        raise ValueError("Artifact path escapes artifact root")
    return candidate


# Example: artifact_path('models/sft_v3/V3-02/main_400/best_adapter')
```

Use separately controlled application files/roots if untrusted callers can supply filenames. Never expose this resolver as a public API parameter.

---

## 8. Colab workflow going forward (conserve credits)

**Only reserve Colab GPU for things the local CPU cannot do:** future base/adapter portability test, a necessary comparative adapter verification, a small inference smoke when changes affect the model path, or GPU capacity validation where the machine is representative. Use **Colab CPU** for Drive inventories and artifact checks (subject to session/storage quotas). For permanent results, save to durable artifact storage, not only `/content` ephemeral disk.

### 8.1 GPU budget policy

- Treat remaining ~10–14 Colab units as a hard budget reserve; these are the user's reported units, not independently verified runtime units.
- Do not re-run Notebooks 23/24/25/27/29 unless a documented code/provenance change truly requires it.
- Always run a cheap CPU validation before a T4 session; use 1.5B or mock for service changes where possible, but don't infer 7B equivalence.
- Use the frozen `7b_v3_natural` LoRA weights and matching base model; no new training by default.
- Capture `nvidia-smi`, installed package versions, exact model and adapter hashes, generation settings, token counts and latency definitions. Separate queue wait from generation and DB execution timings.
- Free previous models / restart runtime between heavyweight GPU runs. Run one model per Colab T4 session.
- Colab GPU does NOT prove Docker GPU host behavior. Never relabel `GPU_CONTAINER_NOT_YET_VERIFIED` as completed.

### 8.2 Paths and bootstrapping in Colab

```python
from google.colab import drive
from pathlib import Path
import os

drive.mount("/content/drive")
root = Path("/content/drive/MyDrive/Prajwal/Projects/SQLSmith")
assert root.exists(), "SQLSmith Drive root missing"
os.environ["SQLSMITH_PROJECT_ROOT"] = str(root)
# Future: point SQLSMITH_ARTIFACT_ROOT to backed-up/copied artifact directory.
```

Use pinned model-serving dependency file for N27/N32; pin versions from the actual successful reports, not just latest PyPI releases. Known earlier 2026 N18 environment used Transformers 4.57.6 / PEFT 0.22.0, but those are not guaranteed to be the frozen N23/N32 runtime. Inspect N23/N32 reports and `pip freeze` before locking.

### 8.3 Colab model smoke, only if necessary

1. CPU verify selected adapter exists and hash matches provenance.
2. Launch T4, load `Qwen/Qwen2.5-Coder-7B-Instruct` and selected 4-bit PEFT adapter using the **same config/prompt** as successful N27/N32.
3. Run <=3 synthetic authorized questions, record correctness and guardrail behavior.
4. Save results with generation config, base revision and immutable SHA; terminate GPU session.
5. Never enable public listeners or connect to real organizational data.

---

## 9. Serving/application architecture and enterprise security gates

### 9.1 Expected API contracts (proposed; compare N26/N32 actual code)

- `GET /health`: process health only (does not assert model readiness).
- `GET /ready`: model/service dependencies loaded, database adapter readiness; never imply production certification.
- `GET /metrics`: internal-only metrics with authentication/network policy.
- `POST /v1/generate`: authorized subject question + schema-view id -> proposed SQL and validation metadata; no execution where not authorized.
- `POST /v1/validate`: policy decisions for an authorized database context; do not let caller submit arbitrary table allowlists.
- `POST /v1/execute`: only server-validated, authorized, read-only SQL, bounded result.
- `POST /v1/generate-execute`: orchestration with separate auth, schema, inference, AST policy, authorizer and execution layers. This route appeared in N32 research source; verify actual endpoints when refactoring.

**Default deny:** If identity, tenant binding, catalog mapping, allowed columns, SQL lineage, read-only DB role, timer, or audit configuration is unavailable, reject rather than auto-fallback. Avoid leaking SQL, prompt, schema, cell values, secrets or personal information in logs.

### 9.2 Nine open production categories (all remain OPEN)

1. **IAM/OIDC and tenant isolation:** cryptographic identity, issuer/audience checks, service identities, session expiry, RBAC/ABAC, cross-tenant penetration testing.
2. **Read-only DB roles and database isolation:** distinct least-privilege roles, grants, RLS for PostgreSQL, no owner/superuser grants, no DDL/DML/cross-schema access.
3. **Query resource governance:** statement timeouts, row/byte limits, lock and CPU budgets, concurrency queues, cancellation and connection pools.
4. **TLS / network / rate limits / secrets rotation:** private ingress, authenticated APIs, service-to-service TLS, secret managers, rotation and rate enforcement.
5. **Schema entitlements and metadata minimization:** show only authorized tables/columns; no schema prompt leakage; deny cross-tenant introspection.
6. **SQL policy security review and fuzzing:** dialect-aware parser, aliases/subqueries/CTEs, unsafe UDFs, views, extensions and hidden access paths; DB privileges remain final gate.
7. **Production telemetry, audit retention and incident response:** request IDs, redaction, event immutability, retention/deletion rules, alerts, runbooks.
8. **GPU serving SLA, concurrency and memory:** true GPU-container tests, reproducible queue/latency/tokens/s under representative traffic, OOM/restart behavior, cost sizing.
9. **Unseen real-world permission scenarios:** independently designed adversarial entitlement tests on isolated non-sensitive enterprise-like schemas and genuine deployment configurations.

N31 assigned control IDs **`IAM-01` through `REAL-09`** in its risk matrix. Preserve the exact IDs and wording from `results/milestone_F/n31_architecture_threat_model/` or `results/milestone_E/n30_production_qualification/` when merging; the descriptions above are a summary, not an authoritative rewrite of that matrix.

### 9.3 Why SQLite research tests are not enough

SQLite authorizer/read-only URI/AST tests provide helpful boundaries for prototype fixtures; they do not verify PostgreSQL's privileges, RLS, role switching, statement timeouts or policy around functions and views. Later PostgreSQL tests must use isolated synthetic DBs and clearly scoped read-only credentials, not a production account. A prompt-based SQL guardrail never replaces DB-level least privilege. Production qualification requires independent security review.

---

## 10. Reproducible local-first testing ladder

**Level 0: static**: lint/format/type check, all Python modules importable, Pydantic models valid, secrets scan, dependency vulnerabilities, pinned lock.

**Level 1: unit (CPU)**: SQL AST allowed/rejected cases, schema allowlist, tenant+column policies, timeouts, output limit, audit redaction; all deterministic.

**Level 2: integration (CPU)**: FastAPI TestClient + two synthetic SQLite tenant fixtures, mock SQL generator, both positive and negative tests. Assert no unsafe statement reaches execution.

**Level 3: service runtime (CPU)**: loopback-bound container or process, `/health`, `/ready`, `/metrics`, graceful shutdown, controlled failures, bounded queue.

**Level 4: real inference (GPU, controlled)**: frozen Qwen adapter, synthetic SQL questions, observable token count/prompt and decode latency; compare against frozen N27 behavior.

**Level 5: real GPU Docker host (NOT YET VERIFIED)**: NVIDIA container runtime, adapter mount permissions, readiness, actual GPU use, CPU/GPU isolation, tested restarts and memory limits.

**Level 6: enterprise staging (not started)**: isolated PostgreSQL synthetic tenant DB, OIDC/IAM, RLS, independent security tests, load, auditing and monitoring.

**Level 7: production release decision:** independent control-owner signoff, threat/incident rollback plan, model and dataset license reviews, tested recovery. **Current decision = NO-GO.**

CI should automatically execute Levels 0–2 on ordinary local/CI runners; heavy GPU runs should be **explicitly opt-in** and not scheduled for every commit.

---

## 11. Future architecture and engineering plan, with exit criteria

### Phase G0 — migration and reproducibility foundation (immediate)

- Read live repository; make an authoritative inventory of notebooks, ZIP source packages, data manifests and artifact destinations.
- Safeguard irreplaceable artifacts outside Drive with a test restore.
- Establish the portable root resolver and a canonical source package; port legacy Python safely.
- Add README, lockfiles, unit/integration tests, and GitHub Actions on synthetic fixtures.
- **Exit:** fresh local clone boots mock gateway and produces repeatable test report; critical adapter/dataset manifests resolve to independent storage.

### Phase G1 — application stabilization

- Move FastAPI from notebook-generated source into `src/sqlsmith`; typed request/response contracts; dependency injection for inference, entitlements and execution.
- Implement explicit policy versioning and audit hashes; database credentials loaded from secret manager in staging.
- Ensure mock backend produces the same validation path as real model; no bypass through a special test route.
- **Exit:** isolated local gateway tests, auth negative tests, no raw SQL/PII in logs.

### Phase G2 — GPU deployment qualification

- A dedicated managed or self-hosted NVIDIA GPU host. Build GPU image with pinned runtime, load 7B base and selected adapter; verify source/adapter hashes.
- Record actual GPU container evidence (Notebook 32 Run 3) and capture concurrency/latency under target input distribution.
- Compare existing PEFT/Transformers approach against optional optimized serving (vLLM/TGI/GGUF/etc.) **only after** matching prompt/accuracy and isolation; these are proposals not implemented solutions.
- **Exit:** actual smoke from running GPU container, memory/latency failure and restart evidence, no public listener, approved secrets handling.

### Phase G3 — enterprise database and identity

- PostgreSQL staging test DB, roles, RLS, table/column permissions, query resource budgets; OIDC or organization-approved identity.
- Formalize schema view and prompt minimization; production-grade audit/retention; failure-safe fallback.
- **Exit:** independent cross-tenant and privileged-object denial, read-only role test, evidence under realistic concurrency.

### Phase G4 — operations and customer pilots

- Monitoring, alerts and runbooks; capacity/SLA targets based on measured representative traffic; cost and sizing; model registry, rollback, secrets rotation.
- Pilot with explicitly approved **non-sensitive/synthetic** enterprise-like questions before any production/private data.
- **Exit:** independent deployment acceptance; risk owners approve closure or document exceptions; release decision updated only from evidence.

### Research extensions (optional, not the immediate priority)

- Better SQL repair for genuinely invalid queries, with strictly bounded attempts and exact safety checks.
- More robust prompt/schema linking and RAG retrieval for large entitled catalogs.
- Guarded value grounding (no leaking row values into prompts unless entitled).
- Dialect extension beyond SQLite to PostgreSQL (and potentially Snowflake/BigQuery later) with dialect-specific policy tests.
- Calibration/confidence, refusal/human review, retrieval-based result explanations, SQL lineage and cost estimation.
- True independent external evaluation set, preserved before any optimization on it.
- Privacy evaluation, prompt injection, tenant leakage, deployment telemetry; never claim success on unseen distribution without evidence.

---

## 12. Project story and skills to demonstrate (truthful portfolio framing)

### What was built

- **Research design and reproducibility:** baselines, official evaluator, data splits, hashes, paired failure analysis, cluster bootstrap intervals, cross-benchmark comparisons and holdout discipline.
- **Deep learning / efficiency:** Qwen2.5-Coder 1.5B and 7B, LoRA/QLoRA 4-bit NF4, PEFT, adapter checkpoints, T4-specific training choices, prompt/label masking, reproducible checkpoint selection.
- **Data engineering:** Spider and BIRD raw-to-chat preprocessing, database-level partitioning, leakage checks, source provenance, SQLite catalog extraction, high-volume artifact management.
- **LLM evaluation:** exact SQL execution comparison and external transfer, syntax vs semantics vs actual result agreement, one-shot validity repair, statistical caution.
- **Backend/system design:** FastAPI, typed API boundaries, source-code extraction, synthetic read-only SQLite gateway, rate/concurrency controls, audit, metrics.
- **Security engineering principles:** least privilege, schema/column entitlements, deny-first AST filtering, database-authorizer enforcement, adversarial tests, tenant-isolation fixtures, STRIDE threat modeling.
- **MLOps / DevOps planning:** adapter registries, SHA hashes, Dockerfile/Compose research source, deployment gates, GPU capacity studies, reproducibility and release handoffs.
- **Technical leadership:** sequential gated milestones, engineering risk registers, documented no-go decisions rather than prematurely claiming release readiness.

### Honest project summary suitable for a portfolio

> Designed and evaluated SQLSmith, a privacy-first open-weight Text-to-SQL research system using Qwen2.5-Coder 1.5B/7B and QLoRA adapters. Built database-disjoint Spider/BIRD training and evaluation pipelines, schema-aware SQL generation, a FastAPI research gateway with SQLite read-only/entitlement enforcement, adversarial security tests, and model-serving benchmarks. On an 828-question internal BIRD-training-derived holdout, the selected 7B V3 Natural model achieved 59.78% SQLite result agreement versus 58.09% for the base 7B; the 1.5B V3 model achieved 27.66% versus 21.50% for its base. Prepared research engineering handoffs, STRIDE threat modeling, and deployment risk matrix. Production deployment remains gated on GPU-container, IAM, PostgreSQL and independent security qualification.

Avoid describing the results as official hidden BIRD test performance, a proven enterprise production system, or 100% safe SQL. External customers, financial results, penetration-test certification and SLA metrics have **not** been established by this project history.

---

## 13. Exact task for Claude: reorganize the GitHub repository without losing research

The following is an instruction that can be pasted verbatim into Claude along with this Markdown and (ideally) connected access to GitHub and an exported **metadata-only** Drive manifest:

> **Role:** Act as Principal ML Engineer + Senior Backend Architect + MLOps/DevSecOps Engineer + Research Reproducibility Reviewer. You must implement a local-first, runnable, documented codebase for SQLSmith from the existing repository `https://github.com/Prajwaln08/SQLSmith.git` and the attached complete handoff. The original project ran in Google Colab and stores >100 GB of large artifacts in Google Drive. I have limited remaining Colab GPU units. **Do not retrain models, run costly GPU benchmarks, use live enterprise credentials, or invent evidence.**
>
> **STEP A — AUDIT FIRST:** Clone the live repository. Print the existing tree, branches/tags, notebook names, source folders, dependencies, large tracked files, unsafe outputs, secrets-risk files, duplicate snapshots, and mismatches versus the handoff. Inspect actual source modules and notebook contracts, especially N21–N25, N26/N28/N29/N32, N33/N34 and Milestone G. Create `docs/MIGRATION_AUDIT.md` with an exact mapping old path -> new path. If GitHub or Drive assets are inaccessible, say exactly what is missing; don't fabricate filenames.
>
> **STEP B — PRESERVE RESEARCH:** Copy/rename canonical notebooks into ordered `notebooks/` only with verified mapping and preserved source, store superseded versions in `notebooks/archive/`. Never overwrite frozen reports or edit model adapter bytes. Keep evaluator commit/flags, old hashes, license records, frozen split definitions, 828-example holdout restrictions and selected adapter IDs.
>
> **STEP C — IMPLEMENT LOCAL PYTHON PACKAGE:** Create `pyproject.toml`, locked requirements, `src/sqlsmith/` API/inference/security/execution/observability/artifacts, environment configurations, data fixtures, deterministic mock, and `pytest` tests. Refactor existing research code instead of discarding it. Do not expose dangerous public endpoints. Read-only database privileges must enforce restrictions independently of LLM/AST. Preserve end-to-end response contracts where feasible, document breaking changes.
>
> **STEP D — ARTIFACT CONTRACT:** Introduce `SQLSMITH_ARTIFACT_ROOT` and a machine-readable `artifacts/manifests/artifact_registry.json` with logical names, old Drive URI, local/remote URI, sizes, SHA-256, role, license, access classification, retention tier and restoration procedure. DVC can be used with an approved remote, but `dvc` metadata is NOT a backup. Generate `scripts/inventory_drive.py`, `backup_artifacts.py`, `verify_artifacts.py`, `restore_check.py`; require explicit confirmations for any deletion. Never copy third-party databases into public Git. Enforce hash checks for primary 7B/secondary 1.5B V3 adapters, source annotations and frozen N24 holdout.
>
> **STEP E — BUILD OFFLINE FIRST:** A single documented local start command should launch a loopback-only FastAPI service using synthetic SQLite fixtures and mock backend with full auth, SQL validation and read-only execution flow. Add `/health`, `/ready`, and appropriately protected `/metrics` plus tests. Qwen/PEFT inference is optional configuration requiring the matching selected adapter in artifact storage; absence of GPU must not stop core CPU tests.
>
> **STEP F — SECURITY/DEPLOYMENT:** Carry forward the nine production NO-GO categories and N31 control IDs; implement testable security controls on synthetic DBs. Containerize the CPU research gateway; provide separate GPU container recipes and a host smoke test, but mark Docker-GPU verification as NOT DONE until actual host evidence is supplied. Keep local vs staging vs production configuration separated. Set `production_approved=false` by default.
>
> **STEP G — DELIVERABLES:** Return: (1) new repo tree; (2) `README.md` with a 10-minute CPU quickstart; (3) full local + Colab runbooks; (4) a Drive->artifact-store migration guide with deletion checklist; (5) versioned model registry; (6) unit/integration/contract/security tests with real output; (7) Docker files; (8) CI workflows; (9) ADRs documenting design choices; (10) model card and quantitative evaluation caveats; (11) rollback and restore test. Make changes in reviewable commits and produce a `CHANGES.md` with mapping from old to new files.
>
> **Acceptance:** From a fresh clone with *no GPU and no 100GB download*, `pip install -e '.[dev]'`, `pytest -q`, and a mock API smoke test must pass on a local laptop. Separately, a user with configured artifact storage and a GPU can verify model adapter hashes and run an optional Qwen smoke test. CI must not require Google Drive access or GPU. The project must not be labeled production ready.
>
> **Non-goals:** No new V4 training, no silently modified historical scores, no copying >100GB to GitHub, no use of sealed holdout gold for training, no bypassing license gates, no exposing sensitive data, and no speculative claims that all nine production controls are closed.

### Required response format from Claude

1. Findings: real repository tree, exact evidence and issues.
2. Proposed migration plan with a no-delete/no-overwrite promise.
3. Concrete files created/changed, plus test results and environment limitations.
4. Local quickstart commands for macOS, Linux and Windows.
5. Artifact transfer instructions including cold-restore proof.
6. Outstanding implementation work and production gates.

---

## 14. Artifact registry schema (example, do not invent populated hashes)

```json
{
  "schema_version": "1.0",
  "project": "SQLSmith",
  "created_utc": "RECORD_ON_EXPORT",
  "artifact_root_legacy": "/content/drive/MyDrive/Prajwal/Projects/SQLSmith",
  "production_approved": false,
  "artifacts": [
    {
      "logical_id": "qwen7b_v3_natural_adapter",
      "relative_path": "models/sft_v3/V3-02/main_400/best_adapter",
      "kind": "peft_adapter_directory",
      "base_model": "Qwen/Qwen2.5-Coder-7B-Instruct",
      "base_revision": "VERIFY_FROM_REPORT",
      "bytes": "FILL_FROM_INVENTORY",
      "sha256_file_manifest": "FILL_AFTER_RECURSIVE_HASH",
      "tier": 0,
      "local_uri": "FILL_AFTER_COPY",
      "durable_remote_uri": "FILL_AFTER_COPY",
      "two_independent_copies_verified": false,
      "restore_test_passed": false,
      "license_status": "VERIFY_ANNOTATION_AND_MODEL_LICENSES"
    },
    {
      "logical_id": "bird_internal_holdout_gold",
      "relative_path": "data/processed/sft_v3_candidate/INTERNAL_HOLDOUT_NOT_FOR_TRAINING/bird_holdout_gold_RESTRICTED.jsonl",
      "kind": "sealed_research_holdout",
      "tier": 0,
      "access_control": "restricted",
      "sha256": "FILL_FROM_ACTUAL_FILE",
      "restore_test_passed": false
    }
  ]
}
```

Adapter **directory** integrity should be a sorted manifest of individual filenames+SHA hashes, or a reproducible canonical tar archive SHA (archive metadata affects digest). Never compare one unexplained legacy 64-character hash to a directory without confirming how it was constructed.

---

## 15. Deployment decision matrix and essential risks

| Evidence category | Research evidence exists? | Production verified? |
|---|---|---|
| Model Spider/BIRD development experiments | Yes | Not a production metric |
| Internal BIRD 828-question holdout agreement | Yes | Not official BIRD hidden-test accuracy |
| Selected LoRA adapter SHA/provenance | Yes, research reports | Restore/new-host check still required |
| Colab 7B/1.5B real inference | Yes | Not a production GPU host |
| FastAPI+SQLite read-only synthetic gateway | Yes | Not PostgreSQL enterprise deployment |
| Synthetic tenant/table/column isolation | Yes | Real IAM/DB isolation not verified |
| Synthetic concurrency/overload tests | Yes | Real GPU queue/SLA not certified |
| STRIDE threat model and nine risks | Yes | Tests/controls only partially implemented |
| Real Qwen 7B GPU container | **No** | **No** |
| Enterprise OIDC/RLS/TLS/secrets/incident response | Design/gaps | **No** |
| Formal independent security assessment | No | **No** |
| Deployment signoff | `PRODUCTION_NO_GO` | **No** |

The current success criterion is an **engineering-ready research package that can be rebuilt and tested locally**, not an unlocked production launch. Don't turn this into a “ready to deploy to customer databases” README until the open controls are addressed.

---

## 16. Final concrete sequence for the project owner

**Week 0 / Immediately — no GPU spend**

1. Run the metadata inventory of all Drive files; export `all_drive_files.csv` and prioritize the largest files.
2. Confirm at least two independent storage targets and enough free space; **do not delete Drive**.
3. Clone the GitHub repository locally and ask Claude to audit the *actual* tree with this document.
4. Copy all canonical notebooks, selected source ZIPs, critical manifests/reports, and all three V3 best adapters; verify file-level SHA.
5. Copy/safeguard the BIRD/Spider dataset snapshots + 69 DB archive, sealed internal holdout and evaluator assets under appropriate access/licensing restrictions.
6. Create the local Python package with mock inference and 2-tenant synthetic SQLite tests; run `pytest -q` on a clean clone.
7. Commit code/docs only; create research tag after verifying tests and artifact manifest.

**Next, still minimal Colab GPU**

8. Validate the backed-up selected adapter on new storage and optionally run one short T4 synthetic Qwen test ONLY if porting changes inference configuration. No retraining.
9. Establish approved GPU VM/docker runtime and complete outstanding N32 GPU Docker host verification when ready.
10. Build the PostgreSQL staging authorization route and execute independent security tests with synthetic data.
11. Reconcile all nine production control evidence owners and signoff criteria; no production launch until they pass.

**Before any Drive deletion**

12. Perform an actual new-device cold restore of a minimal viable research slice including the **model adapter bytes** and at least one dataset/evaluator replay; validate SHA on both copies. Record restoration commands and times, not just “copy finished.”
13. Confirm retention/legal rights for each raw dataset, archives, logs and models; decide whether to retain only approved minimal artifacts or a complete research archive.
14. Only then execute staged deletion/archiving after a written owner decision and an agreed retention interval.

### Preserve this file alongside the repository

Save this handoff in the repository as `docs/SQLSmith_COMPLETE_PROJECT_HANDOFF_LOCAL_COLAB_CLAUDE.md`. It should be versioned as an **onboarding/migration specification**; the live artifacts inventory should be a separate generated machine-readable manifest that is kept up to date.

---

## 17. References and links

**SQLSmith supplied repository:** https://github.com/Prajwaln08/SQLSmith.git (live tree not independently fetched during preparation)

**Project/data and legal context:**
- BIRD benchmark: https://bird-bench.github.io/
- BIRD filtered train page: https://huggingface.co/datasets/birdsql/bird23-train-filtered
- Creative Commons BY-SA 4.0: https://creativecommons.org/licenses/by-sa/4.0/
- Qwen base model 7B: https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct
- Qwen base model 1.5B: https://huggingface.co/Qwen/Qwen2.5-Coder-1.5B-Instruct

**Versioned large data and local operations:**
- GitHub large files: https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github
- GitHub Git LFS: https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-git-large-file-storage
- DVC remote storage: https://dvc.org/doc/user-guide/data-management/remote-storage
- DVC storage backends: https://dvc.org/doc/command-reference/remote/add
- rclone copy: https://rclone.org/commands/rclone_copy/
- rclone check: https://rclone.org/commands/rclone_check/
- Docker Engine: https://docs.docker.com/engine/
- NVIDIA Container Toolkit: https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/

**Project-specific authority order for future changes:** Actual committed code, exact saved source artifact bytes, immutable model+dataset hashes, frozen run configs, official evaluator outputs, and formal signed license/security documents take precedence over this narrative. If they disagree, **stop, document, and reconcile** rather than overwriting evidence.

---

**Final recommendation:** Move application development to local immediately; preserve the 100+ GB dataset/model corpus in independent durable artifact storage; leave Colab as a scarce optional GPU tool; give Claude this spec and the *actual cloned repository* to refactor; do **not** delete Drive until a new-machine restoration proves recovery of the essential model, datasets and evaluation trail. **Production remains NO-GO** pending the nine controls and actual GPU Docker host evidence.
