# ADR-002: Deterministic mock backend and synthetic fixtures

**Status:** Accepted (2026-12-08)

## Context

The owner has limited Colab GPU credit and develops on a laptop without CUDA. CI must not need a
GPU, Google Drive or third-party databases. Real Spider/BIRD databases must not be redistributed.

## Decision

- `inference/mock_backend.py` maps known demo questions to fixed SQL with regex rules. Some rules
  are deliberately hostile (`DROP TABLE`, restricted columns, payroll) so tests and the demo
  exercise the denial paths. Unknown questions fail with `mock_no_match` instead of guessing.
- `fixtures.py` rebuilds the exact Notebook 33/34 tenants (`alpha`, `beta`) atomically at startup:
  identically named tables, restricted `email`/`balance`, an unentitled `internal_payroll`,
  `.invalid` addresses only.
- The mock and Qwen backends share the `SQLGenerator` protocol and the same gateway path. There
  is no test-only bypass route.
- The mock is refused outside `local`/`ci`/`colab`.

## Consequences

- `pytest -q` and the CPU container run anywhere in seconds.
- The mock says nothing about model quality. Model claims come only from the research reports
  ([MODEL_CARD.md](../MODEL_CARD.md)).
- Real-model behaviour still needs the opt-in GPU smoke.
