# Research history: Milestones A–G

SQLSmith was built as a sequence of gated Colab notebooks. Each milestone ends in a written
handoff, and the program ends in an explicit **PRODUCTION_NO_GO** rather than a premature
"ready" claim. Numbers below come from the notebook reports as recorded in
[the project handoff](SQLSmith_COMPLETE_PROJECT_HANDOFF_LOCAL_COLAB_CLAUDE.md). See
[MODEL_CARD.md](MODEL_CARD.md) for all result tables and caveats.

**Question:** can a 1.5B–7B open-weight model running on one GPU inside a company network do
useful text-to-SQL, packaged with trustworthy security controls?

```mermaid
flowchart LR
  A[A · Baselines<br/>01–06] --> B[B · QLoRA V1<br/>07–10] --> C[C · Analysis,<br/>repair, BIRD<br/>11–17]
  C --> D[D · V2 audit,<br/>V3 + sealed holdout<br/>18–24] --> E[E · Serving<br/>prototype<br/>25–30]
  E --> F[F · Threat model,<br/>entitlements, NO-GO<br/>31–35] --> G[G · Workspace<br/>36] --> P[This repo:<br/>src/sqlsmith package]
```

## A: Baselines, evaluator, error analysis (01–06)

Qwen2.5-Coder 1.5B and 7B, zero-shot with the full schema, scored with the official Spider
test-suite evaluator (`--etype exec`, revision `e97acc54…`). Full Spider dev (1,034): **1.5B 42.5%,
7B 73.2%**. Hand review of 1.5B failures found mostly invalid column references and wrong joins
or aggregations. That pointed toward schema linking and validity repair.

## B: QLoRA fine-tuning (07–10)

A database-disjoint Spider SFT set (7,931 train / 717 val). QLoRA V1 reached **59.38%** (1.5B)
and **75.15%** (7B) on Spider dev. A T4-specific fix was non-reentrant gradient checkpointing.

## C: Schema linking, validity, correction, transfer (11–17)

Paired analysis showed a robust 1.5B gain (+12.49 to +22.29 pp, cluster bootstrap) and an
inconclusive 7B gain. Deterministic schema linking reached Top-5 table recall of 99.42%. One-shot
repair of invalid SQL reached 61.90% / 76.69%, reported as model + repair. Semantic correction
added no new correct cases, so it is **not** auto-enabled. On BIRD dev, the 7B fine-tune
**regressed** (51.43% → 48.83%), which reframed the next milestone.

## D: V2 audit, V3 mixed-domain training, sealed holdout (18–24)

V2 (checkpoint-selected, one epoch) did not fix the transfer gap. V3 mixed Spider with
6,597 filtered BIRD training records over 69 databases, split database-disjoint into
4,841 / 928 / **828 sealed holdout**. All 69 SQLite DBs were verified from nested archives, and
a license gate was recorded (not a legal review). Three V3 recipes were trained (V3-02 7B natural,
V3-03 1.5B natural, V3-04 7B balanced). On the internal holdout, **7b_v3_natural** reached 59.78%
vs 58.09% base (CI [−0.70, +4.13], **not decisive**). **1.5b_v3_natural** reached 27.66% vs 21.50%
(CI [+1.99, +10.67]). This is internal agreement, not official BIRD test accuracy.

## E: Serving prototype and reliability (25–30)

Latency and VRAM benchmarks on a T4, then a FastAPI research gateway (`/health`, `/v1/validate`,
`/v1/execute`) with read-only SQLite and an AST policy. Next came real Qwen V3 end-to-end
serving in Colab (3/3 safe requests per model, unsafe and unauthenticated requests rejected),
hardening (10 unsafe SQL cases, rate and concurrency limits) and a CPU container with metrics.
N30 closed with `RESEARCH_HANDOFF_READY` + `PRODUCTION_NO_GO` and nine open categories.

## F: Architecture, entitlements, acceptance (31–35)

N31 produced a STRIDE threat model (15 threats) and nine control categories. N32 verified Qwen 7B
in a Colab GPU smoke, but **Docker GPU host verification was not possible**
(`docker_gpu_host_evidence_valid=false`). N33 built a tenant/table/column entitlement gateway
(5 positive, 10 authorization and 12 unsafe cases). N34 added a 20-case adversarial matrix,
8 resource cases and 64 concurrent tenant-isolation checks. N35 recorded the formal Milestone F
**NO-GO** handoff.

## G: Single-file engineering workspace (36)

Notebook 36 embeds the N32 source package (a ZIP of 18 entries, SHA-256 `44c54b2af6251ac2de30b41bcffb063d290bbfbb77dbb2aac639e4f23eb4c06f`,
re-verified during this migration) and scaffolds a workspace. It is a packaging exercise,
not a production implementation.

## After G: this repository

The research code was consolidated into the tested `src/sqlsmith` package (see
[MIGRATION_AUDIT.md](MIGRATION_AUDIT.md)). It adds a mock backend, a CPU container, CI and an
artifact registry. No model was retrained and no benchmark was re-run.

## Notebook index

Notebooks are kept unmodified and in chronological order. The handoff calls notebook 36
"Milestone G". Notebook 21 is the latest authored revision (v1.5). Earlier 21 revisions exist only
in git history (commit `8f1022d` deleted the original file). Some early notebooks predate the
`SQLSMITH_PROJECT_ROOT` convention and assume Colab Drive paths.

| # | Milestone | Notebook | Purpose | Open |
|---|---|---|---|---|
| 01 | A | [`01_SQLSmith_Baseline.ipynb`](../notebooks/01_SQLSmith_Baseline.ipynb) | Initial Qwen 1.5B Spider baseline (first 50, ~48% provisional) | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/01_SQLSmith_Baseline.ipynb) |
| 02 | A | [`02_Spider_Error_Analysis.ipynb`](../notebooks/02_Spider_Error_Analysis.ipynb) | Spider error diagnosis (invalid columns, joins, aliases) | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/02_Spider_Error_Analysis.ipynb) |
| 03 | A | [`03_Spider_Official_Evaluation.ipynb`](../notebooks/03_Spider_Official_Evaluation.ipynb) | First-50 official test-suite evaluation (1.5B ~42%, 7B ~68%) | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/03_Spider_Official_Evaluation.ipynb) |
| 04 | A | [`04_Qwen_7B_Baseline.ipynb`](../notebooks/04_Qwen_7B_Baseline.ipynb) | Qwen 7B baseline | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/04_Qwen_7B_Baseline.ipynb) |
| 05 | A | [`05_Milestone_A_Report.ipynb`](../notebooks/05_Milestone_A_Report.ipynb) | Milestone A report | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/05_Milestone_A_Report.ipynb) |
| 06 | A | [`06_Full_Spider_Benchmark.ipynb`](../notebooks/06_Full_Spider_Benchmark.ipynb) | Full Spider dev (1,034): 1.5B 42.5%, 7B 73.2% | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/06_Full_Spider_Benchmark.ipynb) |
| 07 | B | [`07_SFT_Dataset_Preparation.ipynb`](../notebooks/07_SFT_Dataset_Preparation.ipynb) | SFT dataset preparation: database-disjoint Spider train/val | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/07_SFT_Dataset_Preparation.ipynb) |
| 08 | B | [`08_QLoRA_SFT_1_5B.ipynb`](../notebooks/08_QLoRA_SFT_1_5B.ipynb) | QLoRA V1, 1.5B | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/08_QLoRA_SFT_1_5B.ipynb) |
| 09 | B | [`09_QLoRA_SFT_7B.ipynb`](../notebooks/09_QLoRA_SFT_7B.ipynb) | QLoRA V1, 7B on a T4 | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/09_QLoRA_SFT_7B.ipynb) |
| 10 | B | [`10_SFT_Comparative_Evaluation.ipynb`](../notebooks/10_SFT_Comparative_Evaluation.ipynb) | SFT comparative evaluation on Spider dev | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/10_SFT_Comparative_Evaluation.ipynb) |
| 11 | C | [`11_SFT_Error_Analysis.ipynb`](../notebooks/11_SFT_Error_Analysis.ipynb) | Paired SFT error analysis + cluster bootstrap | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/11_SFT_Error_Analysis.ipynb) |
| 12 | C | [`12_Schema_Linking_and_SQL_Validation.ipynb`](../notebooks/12_Schema_Linking_and_SQL_Validation.ipynb) | Schema linking and read-only SQL validation | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/12_Schema_Linking_and_SQL_Validation.ipynb) |
| 13 | C | [`13_SQL_Error_Repair_Experiment.ipynb`](../notebooks/13_SQL_Error_Repair_Experiment.ipynb) | Controlled one-shot invalid-SQL repair | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/13_SQL_Error_Repair_Experiment.ipynb) |
| 14 | C | [`14_Semantic_Error_Analysis.ipynb`](../notebooks/14_Semantic_Error_Analysis.ipynb) | Semantic error analysis (detector limits) | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/14_Semantic_Error_Analysis.ipynb) |
| 15 | C | [`15_Controlled_Semantic_Correction.ipynb`](../notebooks/15_Controlled_Semantic_Correction.ipynb) | Controlled semantic correction (canonical N15) | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/15_Controlled_Semantic_Correction.ipynb) |
| 16 | C | [`16_BIRD_Independent_Reliability_Benchmark.ipynb`](../notebooks/16_BIRD_Independent_Reliability_Benchmark.ipynb) | Independent BIRD dev benchmark (transfer) | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/16_BIRD_Independent_Reliability_Benchmark.ipynb) |
| 17 | C | [`17_Cross_Benchmark_Training_Audit.ipynb`](../notebooks/17_Cross_Benchmark_Training_Audit.ipynb) | Cross-benchmark training audit | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/17_Cross_Benchmark_Training_Audit.ipynb) |
| 18 | D | [`18_QLoRA_SFT_V2.ipynb`](../notebooks/18_QLoRA_SFT_V2.ipynb) | QLoRA SFT V2 (checkpoint-selected) | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/18_QLoRA_SFT_V2.ipynb) |
| 19 | D | [`19_SFT_V2_Cross_Benchmark_Evaluation.ipynb`](../notebooks/19_SFT_V2_Cross_Benchmark_Evaluation.ipynb) | SFT V2 Spider/BIRD comparison | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/19_SFT_V2_Cross_Benchmark_Evaluation.ipynb) |
| 20 | D | [`20_Cross_Benchmark_Generalization_and_SFT_V3_Design.ipynb`](../notebooks/20_Cross_Benchmark_Generalization_and_SFT_V3_Design.ipynb) | Generalization audit and V3 design | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/20_Cross_Benchmark_Generalization_and_SFT_V3_Design.ipynb) |
| 21 | D | [`21_V3_Data_Provenance_and_Holdout_Design_v1_5.ipynb`](../notebooks/21_V3_Data_Provenance_and_Holdout_Design_v1_5.ipynb) | BIRD provenance + holdout design, **v1.5** (earlier revisions in git history) | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/21_V3_Data_Provenance_and_Holdout_Design_v1_5.ipynb) |
| 22 | D | [`22_Controlled_SFT_V3_Data_and_Prompt_Experiments.ipynb`](../notebooks/22_Controlled_SFT_V3_Data_and_Prompt_Experiments.ipynb) | Frozen V3 data/prompt recipes | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/22_Controlled_SFT_V3_Data_and_Prompt_Experiments.ipynb) |
| 23 | D | [`23_QLoRA_SFT_V3_Training.ipynb`](../notebooks/23_QLoRA_SFT_V3_Training.ipynb) | QLoRA V3 training (smoke + main runs) | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/23_QLoRA_SFT_V3_Training.ipynb) |
| 24 | D | [`24_SFT_V3_Frozen_Holdout_Evaluation.ipynb`](../notebooks/24_SFT_V3_Frozen_Holdout_Evaluation.ipynb) | Frozen 828-question internal holdout evaluation | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/24_SFT_V3_Frozen_Holdout_Evaluation.ipynb) |
| 25 | E | [`25_Model_Selection_Inference_and_Deployment_Readiness.ipynb`](../notebooks/25_Model_Selection_Inference_and_Deployment_Readiness.ipynb) | Model selection, serving benchmark, guardrails | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/25_Model_Selection_Inference_and_Deployment_Readiness.ipynb) |
| 26 | E | [`26_SQLSmith_Serving_API_and_Secure_SQL_Execution.ipynb`](../notebooks/26_SQLSmith_Serving_API_and_Secure_SQL_Execution.ipynb) | FastAPI research gateway + read-only SQL execution | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/26_SQLSmith_Serving_API_and_Secure_SQL_Execution.ipynb) |
| 27 | E | [`27_Qwen_V3_End_to_End_Text_to_SQL_Serving.ipynb`](../notebooks/27_Qwen_V3_End_to_End_Text_to_SQL_Serving.ipynb) | Real Qwen V3 end-to-end serving (Colab GPU) | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/27_Qwen_V3_End_to_End_Text_to_SQL_Serving.ipynb) |
| 28 | E | [`28_Serving_Reliability_Concurrency_and_Security_Hardening.ipynb`](../notebooks/28_Serving_Reliability_Concurrency_and_Security_Hardening.ipynb) | Serving reliability, concurrency, hardening | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/28_Serving_Reliability_Concurrency_and_Security_Hardening.ipynb) |
| 29 | E | [`29_Containerized_Serving_Observability_and_GPU_Capacity.ipynb`](../notebooks/29_Containerized_Serving_Observability_and_GPU_Capacity.ipynb) | Container + observability; Colab GPU queue capacity | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/29_Containerized_Serving_Observability_and_GPU_Capacity.ipynb) |
| 30 | E | [`30_Production_Readiness_Qualification_and_Engineering_Handoff.ipynb`](../notebooks/30_Production_Readiness_Qualification_and_Engineering_Handoff.ipynb) | Research engineering handoff (10/10 evidence) | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/30_Production_Readiness_Qualification_and_Engineering_Handoff.ipynb) |
| 31 | F | [`31_Production_Architecture_and_Threat_Modeling.ipynb`](../notebooks/31_Production_Architecture_and_Threat_Modeling.ipynb) | Architecture + STRIDE threat model (15 threats) | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/31_Production_Architecture_and_Threat_Modeling.ipynb) |
| 32 | F | [`32_Containerized_Qwen_7B_V3_GPU_Serving.ipynb`](../notebooks/32_Containerized_Qwen_7B_V3_GPU_Serving.ipynb) | GPU container design + Colab GPU smoke (Docker host unverified) | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/32_Containerized_Qwen_7B_V3_GPU_Serving.ipynb) |
| 33 | F | [`33_Enterprise_SQL_Execution_Gateway_and_Database_Entitlements.ipynb`](../notebooks/33_Enterprise_SQL_Execution_Gateway_and_Database_Entitlements.ipynb) | Tenant/table/column entitlement gateway | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/33_Enterprise_SQL_Execution_Gateway_and_Database_Entitlements.ipynb) |
| 34 | F | [`34_Reliability_Adversarial_Security_and_Authorization_Qualification.ipynb`](../notebooks/34_Reliability_Adversarial_Security_and_Authorization_Qualification.ipynb) | Adversarial, resource and concurrency qualification | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/34_Reliability_Adversarial_Security_and_Authorization_Qualification.ipynb) |
| 35 | F | [`35_Deployment_Acceptance_Evidence_Review_and_Milestone_F_Handoff.ipynb`](../notebooks/35_Deployment_Acceptance_Evidence_Review_and_Milestone_F_Handoff.ipynb) | Milestone F acceptance: NO-GO handoff | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/35_Deployment_Acceptance_Evidence_Review_and_Milestone_F_Handoff.ipynb) |
| 36 | G | [`36_G_SQLSmith_Single_File_Milestone.ipynb`](../notebooks/36_G_SQLSmith_Single_File_Milestone.ipynb) | Single-file Milestone G workspace (embedded N32 source) | [Colab](https://colab.research.google.com/github/Prajwaln08/SQLSmith/blob/main/notebooks/36_G_SQLSmith_Single_File_Milestone.ipynb) |
