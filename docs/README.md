# SQLSmith documentation

| Document | What it covers |
|---|---|
| [ARCHITECTURE.md](ARCHITECTURE.md) | Request lifecycle, the two SQL gates, module map, API, error codes, audit, configuration |
| [SECURITY_MODEL.md](SECURITY_MODEL.md) | STRIDE summary, nine control categories (implemented vs open), PRODUCTION_NO_GO enforcement, limitations |
| [MODEL_CARD.md](MODEL_CARD.md) | Qwen2.5-Coder QLoRA adapters, data splits, prompt contract, all results with caveats |
| [RESEARCH_HISTORY.md](RESEARCH_HISTORY.md) | Milestones A–G narrative and the full notebook index with Colab links |
| [LOCAL_DEVELOPMENT.md](LOCAL_DEVELOPMENT.md) | macOS/Linux/Windows quickstart, tests, demo, Docker, troubleshooting |
| [COLAB_GPU_RUNBOOK.md](COLAB_GPU_RUNBOOK.md) | Credit-conserving GPU policy, adapter verification, opt-in Qwen smoke |
| [ARTIFACTS_AND_MIGRATION.md](ARTIFACTS_AND_MIGRATION.md) | The 100+ GB Drive corpus: tiers, registry, backup/verify/restore workflow, deletion gate |
| [DEPLOYMENT.md](DEPLOYMENT.md) | Testing ladder status, CPU and GPU containers, GPU host evidence, rollback, production gates |
| [MIGRATION_AUDIT.md](MIGRATION_AUDIT.md) | What the repo contained before, old→new mapping, intentional behaviour changes, gaps |
| [decisions/](decisions/) | ADR-001…006: two gates, mock + fixtures, no existence oracle, artifacts outside Git, NO-GO in code, strict SQL subset |
| [SQLSmith_COMPLETE_PROJECT_HANDOFF_LOCAL_COLAB_CLAUDE.md](SQLSmith_COMPLETE_PROJECT_HANDOFF_LOCAL_COLAB_CLAUDE.md) | Original migration specification and project history (versioned as received) |
