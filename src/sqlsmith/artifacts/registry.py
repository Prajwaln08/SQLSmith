"""Machine-readable artifact registry (artifacts/manifests/artifact_registry.json).

The registry says where each research artifact lives, how to verify it, and what its retention tier
is. It never contains the bytes. ``verify_registry`` checks a local artifact root against it and
reports, per artifact: missing / present-unpinned / verified / MISMATCH.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from sqlsmith.artifacts.manifest import directory_manifest, manifest_digest, sha256_file
from sqlsmith.artifacts.resolver import artifact_path

PLACEHOLDER_PREFIXES = ("FILL", "VERIFY", "RECORD")
REQUIRED_KEYS = {"logical_id", "relative_path", "kind", "tier"}


def _is_pinned(value: object) -> bool:
    return (
        isinstance(value, str) and len(value) == 64 and not value.startswith(PLACEHOLDER_PREFIXES)
    )


@dataclass(frozen=True)
class VerificationResult:
    logical_id: str
    relative_path: str
    status: str  # missing | present_unpinned | verified | mismatch
    detail: str = ""


def load_registry(path: Path) -> dict:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if data.get("production_approved") is not False:
        raise ValueError("Registry must state production_approved: false")
    ids = set()
    for art in data.get("artifacts", []):
        missing = REQUIRED_KEYS - art.keys()
        if missing:
            raise ValueError(f"Artifact entry missing keys {sorted(missing)}: {art}")
        if art["logical_id"] in ids:
            raise ValueError(f"Duplicate logical_id {art['logical_id']}")
        ids.add(art["logical_id"])
    return data


def verify_registry(registry: dict, root: Path) -> list[VerificationResult]:
    results: list[VerificationResult] = []
    for art in registry.get("artifacts", []):
        lid, rel = art["logical_id"], art["relative_path"]
        path = artifact_path(rel, root)
        if not path.exists():
            results.append(VerificationResult(lid, rel, "missing"))
            continue
        file_pin = art.get("sha256")
        dir_pin = art.get("sha256_file_manifest")
        weights_pin = art.get("adapter_model_safetensors_sha256")
        if path.is_file() and _is_pinned(file_pin):
            ok = sha256_file(path) == file_pin
            results.append(VerificationResult(lid, rel, "verified" if ok else "mismatch", "sha256"))
        elif path.is_dir() and _is_pinned(dir_pin):
            ok = manifest_digest(directory_manifest(path)) == dir_pin
            results.append(
                VerificationResult(
                    lid, rel, "verified" if ok else "mismatch", "sha256_file_manifest"
                )
            )
        elif path.is_dir() and _is_pinned(weights_pin):
            weights = path / "adapter_model.safetensors"
            ok = weights.is_file() and sha256_file(weights) == weights_pin
            results.append(
                VerificationResult(
                    lid, rel, "verified" if ok else "mismatch", "adapter_model.safetensors"
                )
            )
        else:
            results.append(
                VerificationResult(lid, rel, "present_unpinned", "no verified hash recorded yet")
            )
    return results
