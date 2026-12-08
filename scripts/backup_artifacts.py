#!/usr/bin/env python3
"""Copy registry artifacts from a source root to a backup root, re-hashing every file.

Never overwrites a differing file, never deletes anything, never touches the source.
Run it once per independent destination (e.g. external SSD, then object-store mount).

    python scripts/backup_artifacts.py --src /path/to/Drive/SQLSmith --dst /Volumes/BACKUP/SQLSmith \
        [--tier 0] [--registry artifacts/manifests/artifact_registry.json]

Prints a per-artifact manifest digest. Record these in the registry (sha256_file_manifest /
sha256) only after comparing them across BOTH destinations.
"""

import argparse
import json
from pathlib import Path

from sqlsmith.artifacts.manifest import CopyConflict, copy_verified, manifest_digest
from sqlsmith.artifacts.registry import load_registry
from sqlsmith.artifacts.resolver import artifact_path


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--src", required=True)
    ap.add_argument("--dst", required=True)
    ap.add_argument("--registry", default="artifacts/manifests/artifact_registry.json")
    ap.add_argument("--tier", type=int, default=None, help="only artifacts of this tier")
    args = ap.parse_args()

    registry = load_registry(Path(args.registry))
    report, failures = [], 0
    for art in registry["artifacts"]:
        if args.tier is not None and art["tier"] != args.tier:
            continue
        src = artifact_path(art["relative_path"], Path(args.src))
        if not src.exists():
            report.append({"logical_id": art["logical_id"], "status": "missing_at_source"})
            continue
        dst = artifact_path(art["relative_path"], Path(args.dst))
        try:
            entries = copy_verified(src, dst)
        except CopyConflict as exc:
            failures += 1
            report.append(
                {"logical_id": art["logical_id"], "status": "conflict", "detail": str(exc)}
            )
            continue
        report.append(
            {
                "logical_id": art["logical_id"],
                "status": "copied_and_verified",
                "files": len(entries),
                "bytes": sum(e.size_bytes for e in entries),
                "sha256_file_manifest": manifest_digest(entries),
            }
        )
    print(json.dumps(report, indent=2))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
