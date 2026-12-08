"""Hashing, directory manifests, inventories and copy-with-verification.

Directory integrity is a *sorted manifest* of (relative path, size, SHA-256) lines. Its digest is
reproducible across machines, unlike a tar/zip digest that depends on archive metadata
(handoff §14). Nothing in this module deletes or overwrites differing files.
"""

from __future__ import annotations

import csv
import datetime as dt
import hashlib
import shutil
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

CHUNK = 8 * 1024 * 1024


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as fh:
        for block in iter(lambda: fh.read(CHUNK), b""):
            digest.update(block)
    return digest.hexdigest()


@dataclass(frozen=True)
class FileEntry:
    relative_path: str
    size_bytes: int
    sha256: str


def _iter_files(root: Path) -> Iterator[Path]:
    for p in sorted(root.rglob("*")):
        if p.is_file() and not p.is_symlink() and p.name != ".DS_Store":
            yield p


def directory_manifest(root: Path) -> list[FileEntry]:
    root = Path(root).resolve(strict=True)
    if root.is_file():
        return [FileEntry(root.name, root.stat().st_size, sha256_file(root))]
    return [
        FileEntry(p.relative_to(root).as_posix(), p.stat().st_size, sha256_file(p))
        for p in _iter_files(root)
    ]


def manifest_digest(entries: list[FileEntry]) -> str:
    lines = "".join(
        f"{e.relative_path}\t{e.size_bytes}\t{e.sha256}\n"
        for e in sorted(entries, key=lambda e: e.relative_path)
    )
    return hashlib.sha256(lines.encode("utf-8")).hexdigest()


def write_inventory(root: Path, out_csv: Path) -> tuple[int, int]:
    """Metadata-only inventory (no hashing): safe to run over a 100+ GB Drive mount."""
    root = Path(root).resolve(strict=True)
    rows = []
    for p in root.rglob("*"):
        if not p.is_file():
            continue
        st = p.stat()
        rows.append(
            {
                "relative_path": p.relative_to(root).as_posix(),
                "bytes": st.st_size,
                "modified_utc": dt.datetime.fromtimestamp(st.st_mtime, dt.UTC).isoformat(),
                "suffix": p.suffix.lower(),
            }
        )
    rows.sort(key=lambda r: r["bytes"], reverse=True)
    out_csv = Path(out_csv)
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    with out_csv.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=["relative_path", "bytes", "modified_utc", "suffix"])
        writer.writeheader()
        writer.writerows(rows)
    return len(rows), sum(r["bytes"] for r in rows)


class CopyConflict(RuntimeError):
    pass


def copy_verified(src: Path, dst: Path) -> list[FileEntry]:
    """Copy a file or directory tree, then re-hash both sides.

    Existing identical files are skipped; an existing *different* file aborts the copy
    (``CopyConflict``). The source is never modified and nothing is ever deleted.
    """
    src = Path(src).resolve(strict=True)
    dst = Path(dst).resolve()
    if dst.is_relative_to(src):
        raise CopyConflict("Destination must not be inside the source")
    source_entries = directory_manifest(src)
    pairs = (
        [(src, dst)]
        if src.is_file()
        else [(src / e.relative_path, dst / e.relative_path) for e in source_entries]
    )
    for (s, d), entry in zip(pairs, source_entries, strict=True):
        if d.exists():
            if sha256_file(d) != entry.sha256:
                raise CopyConflict(f"Refusing to overwrite a different file: {d}")
            continue
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(s, d)
        if sha256_file(d) != entry.sha256:
            raise CopyConflict(f"Hash mismatch after copy: {d}")
    return source_entries
