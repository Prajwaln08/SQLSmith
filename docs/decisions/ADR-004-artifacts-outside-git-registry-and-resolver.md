# ADR-004: Artifacts outside Git, with a registry and a path resolver

**Status:** Accepted (2026-12-08)

## Context

The research left more than 100 GB in Google Drive (adapters, DB archives, predictions), and the
notebooks hardcode `/content/drive/MyDrive/Prajwal/Projects/SQLSmith/…`. Git and Git LFS are
unsuitable for this volume and for licensed third-party databases. A single giant ZIP is fragile.

## Decision

- No weights, databases, archives or results are committed (`.gitignore`, `.dockerignore`).
- `artifacts/manifests/artifact_registry.json` catalogs each artifact: logical id, relative path,
  tier, provenance, license status, and pins (`sha256`, `sha256_file_manifest`,
  `adapter_model_safetensors_sha256`). Values copied from reports are stored as `reported_*`
  (identifying, not verified). Placeholders stay placeholders.
- `sqlsmith.artifacts.resolver.artifact_path(relative)` maps logical paths under
  `SQLSMITH_ARTIFACT_ROOT` (legacy `SQLSMITH_PROJECT_ROOT`) and rejects absolute paths, `..` and symlink escapes.
- Directory integrity uses a sorted per-file manifest digest. Copies re-hash both sides and never
  overwrite or delete.
- A test forbids marking any artifact backed-up or restore-tested without evidence.

## Consequences

- The same code runs against a laptop SSD, NAS, Colab mount or container volume.
- The registry is a map, not a backup. Drive deletion stays blocked by the checklist in
  [ARTIFACTS_AND_MIGRATION.md](../ARTIFACTS_AND_MIGRATION.md).
- DVC can be layered on later with an approved remote.
