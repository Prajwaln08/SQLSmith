"""Portable artifact path resolver (handoff §7.5).

Notebooks wrote to ``/content/drive/MyDrive/Prajwal/Projects/SQLSmith/<relative>``. Code now asks
for a *logical relative path* and this resolver maps it under ``SQLSMITH_ARTIFACT_ROOT``. The same
relative paths therefore work on a laptop, an external SSD, a Colab Drive mount or a container
volume, without symlinks. Never expose this as a caller-controlled API parameter.
"""

from __future__ import annotations

import os
from pathlib import Path, PurePosixPath

LEGACY_COLAB_ROOT = PurePosixPath("/content/drive/MyDrive/Prajwal/Projects/SQLSmith")


def artifact_root(explicit: Path | None = None) -> Path:
    if explicit is not None:
        return Path(explicit).expanduser().resolve()
    for var in ("SQLSMITH_ARTIFACT_ROOT", "SQLSMITH_PROJECT_ROOT"):
        raw = os.environ.get(var, "").strip()
        if raw:
            return Path(raw).expanduser().resolve()
    raise RuntimeError("Set SQLSMITH_ARTIFACT_ROOT (or legacy SQLSMITH_PROJECT_ROOT)")


def artifact_path(relative: str, root: Path | None = None) -> Path:
    base = artifact_root(root)
    rel = PurePosixPath(str(relative).replace("\\", "/"))
    if rel.is_absolute() or ".." in rel.parts or not rel.parts:
        raise ValueError("Artifact path must be a safe, non-empty relative path")
    candidate = (base / Path(*rel.parts)).resolve()
    if not candidate.is_relative_to(base):
        raise ValueError("Artifact path escapes the artifact root")
    return candidate


def from_legacy_colab_path(path: str) -> str:
    """Translate a recorded Colab Drive path into a logical relative path."""
    p = PurePosixPath(path)
    if not p.is_relative_to(LEGACY_COLAB_ROOT):
        raise ValueError("Not a path under the legacy Colab SQLSmith root")
    return str(p.relative_to(LEGACY_COLAB_ROOT))
