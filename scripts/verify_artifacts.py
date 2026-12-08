#!/usr/bin/env python3
"""Verify an artifact root against artifacts/manifests/artifact_registry.json.

    python scripts/verify_artifacts.py --root /Volumes/BACKUP/SQLSmith

Equivalent to `sqlsmith artifacts verify`. Exit code 1 on any hash mismatch.
"""

import sys

from sqlsmith.cli import main

if __name__ == "__main__":
    raise SystemExit(main(["artifacts", "verify", *sys.argv[1:]]))
