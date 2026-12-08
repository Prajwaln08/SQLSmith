#!/usr/bin/env python3
"""Metadata-only inventory of the SQLSmith Drive folder (no hashing, no copying, CPU only).

Colab (after drive.mount):
    !pip install -q git+https://github.com/Prajwaln08/SQLSmith.git
    !python scripts/inventory_drive.py /content/drive/MyDrive/Prajwal/Projects/SQLSmith \
        --out /content/drive/MyDrive/Prajwal/Projects/SQLSmith/results/migration_audit/all_drive_files.csv

Screen the CSV for sensitive file names before committing it under artifacts/manifests/.
"""

import argparse
import csv
from pathlib import Path

from sqlsmith.artifacts.manifest import write_inventory


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("root")
    ap.add_argument("--out", required=True)
    ap.add_argument("--top", type=int, default=30, help="print the N largest files")
    args = ap.parse_args()
    count, total = write_inventory(Path(args.root), Path(args.out))
    print(f"files: {count}  size: {total / 1024**3:.2f} GiB  -> {args.out}")
    with open(args.out, encoding="utf-8") as fh:
        for i, row in enumerate(csv.DictReader(fh)):
            if i >= args.top:
                break
            print(f"{int(row['bytes']) / 1024**3:9.3f} GiB  {row['relative_path']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
