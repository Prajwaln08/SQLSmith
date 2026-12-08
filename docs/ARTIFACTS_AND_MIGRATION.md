# Artifacts and migration (the 100+ GB problem)

The research produced more than 100 GB in Google Drive: adapters, checkpoints, SQLite databases,
archives, predictions and reports. **None of it belongs in Git**, and **none of it may be
deleted** until the deletion gate below is fully satisfied. This repository holds the *map*
(registry, hashes, procedures), never the bytes.

> Do not delete the Drive folder on the strength of a Git push, this document or a DVC pointer.
> Model adapters, sealed holdout gold and paired predictions cannot be regenerated from code.

## Storage model

| Layer | What | Where |
|---|---|---|
| 1: active artifact store | immutable bytes | two independent destinations: an external SSD/NAS **and** an off-device store (GCS/S3-compatible or institution-approved) |
| 2: reproducibility metadata | registry, manifests, evaluator revisions, configs, restore guide | this repo: `artifacts/manifests/`, `configs/`, `docs/` |

Code never hardcodes Colab paths. It asks for a **logical relative path** (e.g.
`models/sft_v3/V3-02/main_400/best_adapter`), which `sqlsmith.artifacts.resolver.artifact_path`
maps under `SQLSMITH_ARTIFACT_ROOT` (legacy `SQLSMITH_PROJECT_ROOT` is also accepted). Absolute
paths, `..` and symlink escapes are rejected. `from_legacy_colab_path()` translates recorded
`/content/drive/MyDrive/Prajwal/Projects/SQLSmith/…` paths.

## Retention tiers

| Tier | Examples | Before any Drive deletion |
|---|---|---|
| **0: irreplaceable** | V3 best adapters (V3-02/03/04), N23 reports, N21/N22 frozen manifests, N24 per-example predictions + sealed holdout gold, model registry, source snapshots, approvals | copy to **two** destinations; verify full SHA-256; restore test |
| **1: essential replay** | Spider/BIRD sources + 69 DBs, evaluator versions, V1/V2 adapters, inference configs | copy and hash, or prove licensed deterministic reacquisition with exact revision and checksums |
| **2: history** | intermediate checkpoints, smoke logs, duplicate package builds | case-by-case; keep important restart points + manifest |
| **3: regenerable** | HF caches, temporary extractions, runtime caches, duplicate ZIPs | delete only after the source/revision is identified and the main backup verified |

No size estimate for the post-cleanup footprint is claimed until an inventory exists.

## The registry: `artifacts/manifests/artifact_registry.json`

Each entry has `logical_id`, `relative_path`, `kind` and `tier`, plus optional fields:

| Field | Meaning |
|---|---|
| `sha256` | pinned hash of a single file |
| `sha256_file_manifest` | pinned digest of a directory manifest (sorted `path\tsize\tsha256` lines) |
| `adapter_model_safetensors_sha256` | pinned hash of the adapter weights file |
| `reported_*` | values copied from notebook reports: **identifying, not verified pins** |
| `base_model`, `base_revision`, `license_status`, `access_classification` | provenance and handling |
| `local_uri`, `durable_remote_uri` | where verified copies live |
| `two_independent_copies_verified`, `restore_test_passed` | currently **false for every entry**, and a test enforces this until evidence exists |

Values starting with `FILL`, `VERIFY` or `RECORD` are deliberate placeholders. Never invent them.
The registry must declare `"production_approved": false`.

`sqlsmith artifacts verify` reports each entry as:

| Status | Meaning |
|---|---|
| `missing` | path not found under the root |
| `present_unpinned` | path exists but no verified hash is recorded yet |
| `verified` | bytes match the pinned hash |
| `mismatch` | bytes differ from the pin; exit code 1 |

Directory digests are reproducible across machines, unlike tar/zip digests that depend on
archive metadata. A legacy 64-character hash is never compared to a directory until it is known
how that hash was computed.

## Workflow

```bash
# 1. Metadata-only inventory (no hashing; safe on a Drive mount; Colab CPU runtime is fine)
python scripts/inventory_drive.py /content/drive/MyDrive/Prajwal/Projects/SQLSmith --out all_drive_files.csv
#    (= sqlsmith artifacts inventory ROOT --out CSV)

# 2. Copy Tier 0 to destination #1 and #2. Re-hashes both sides; never overwrites a different
#    file and never deletes anything.
#    Copies every registry artifact of the chosen tier and prints its sha256_file_manifest.
python scripts/backup_artifacts.py --src "$SRC" --dst /Volumes/SQLSMITH_BACKUP --tier 0
python scripts/backup_artifacts.py --src "$SRC" --dst /mnt/second-destination --tier 0
#    (single path instead: sqlsmith artifacts copy SRC DST)

# 3. Compute manifests and pin them in the registry (by reviewed PR)
sqlsmith artifacts manifest "/Volumes/SQLSMITH_BACKUP/models/sft_v3/V3-02/main_400/best_adapter"

# 4. Verify every destination against the registry
python scripts/verify_artifacts.py --root /Volumes/SQLSMITH_BACKUP
#    (= sqlsmith artifacts verify --root ROOT [--registry FILE])

# 5. Cold restore test on a different machine/directory
python scripts/restore_check.py --root /path/to/restored/copy
#    verifies the registry against the restored root, then runs an in-process mock gateway smoke
```

Only after step 5 succeeds may `two_independent_copies_verified` / `restore_test_passed` be set
to `true` for an artifact, in a PR that includes the command output.

### rclone (read-only source)

```bash
rclone lsd gdrive:            # confirm whether the prefix is MyDrive/… or not
rclone copy "gdrive:MyDrive/Prajwal/Projects/SQLSmith" "/Volumes/SQLSMITH_BACKUP/SQLSmith" \
  --progress --transfers 4 --checkers 8 --log-file sqlsmith_rclone_copy.log
rclone check "gdrive:MyDrive/Prajwal/Projects/SQLSmith" "/Volumes/SQLSMITH_BACKUP/SQLSmith" \
  --size-only --one-way --log-file sqlsmith_rclone_check.log
```

Use `copy`, never `sync` (sync can delete). `--size-only` proves sizes, not identity: always
follow with SHA-256 verification (step 4).

### DVC (optional, later)

DVC pointer files are **metadata, not a backup**. Only after an independent verified backup:
`dvc init`, add a durable remote you own (not Drive as the only remote), `dvc add` selected
approved folders, `dvc push`, then `dvc pull` into a clean clone and verify hashes. Do not
`dvc add` the whole 100+ GB without a cost and retention plan.

### Licensing and access

Never put third-party database archives (Spider/BIRD) in a public repository. The
`INTERNAL_HOLDOUT_NOT_FOR_TRAINING` folder is restricted. Keep it segregated with access control.
`21_license_review.json` (`APPROVED_EXPORT`) is a notebook gate, not a legal review.

## Deletion gate (handoff §6.7): do not remove Drive until **all** are true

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
