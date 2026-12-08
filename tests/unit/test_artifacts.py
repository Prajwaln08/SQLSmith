import json
from pathlib import Path

import pytest

from sqlsmith.artifacts.manifest import (
    CopyConflict,
    copy_verified,
    directory_manifest,
    manifest_digest,
    sha256_file,
    write_inventory,
)
from sqlsmith.artifacts.registry import load_registry, verify_registry
from sqlsmith.artifacts.resolver import artifact_path, from_legacy_colab_path

REPO = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("bad", ["/etc/passwd", "../x", "a/../../x", "", "..\\x"])
def test_resolver_rejects_unsafe_paths(tmp_path, bad):
    with pytest.raises(ValueError):
        artifact_path(bad, tmp_path)


def test_resolver_maps_relative_and_legacy_paths(tmp_path):
    rel = from_legacy_colab_path(
        "/content/drive/MyDrive/Prajwal/Projects/SQLSmith/models/sft_v3/V3-02/main_400/best_adapter"
    )
    assert rel == "models/sft_v3/V3-02/main_400/best_adapter"
    assert artifact_path(rel, tmp_path) == tmp_path.resolve() / rel
    with pytest.raises(ValueError):
        from_legacy_colab_path("/tmp/elsewhere")


def test_resolver_blocks_symlink_escape(tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    root = tmp_path / "root"
    root.mkdir()
    (root / "link").symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError):
        artifact_path("link/file", root)


def _tree(root: Path):
    (root / "sub").mkdir(parents=True)
    (root / "a.txt").write_text("alpha")
    (root / "sub" / "b.bin").write_bytes(b"\x00\x01")


def test_manifest_is_deterministic_and_content_sensitive(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    _tree(a)
    _tree(b)
    da, db = manifest_digest(directory_manifest(a)), manifest_digest(directory_manifest(b))
    assert da == db
    (b / "a.txt").write_text("alphA")
    assert manifest_digest(directory_manifest(b)) != da


def test_copy_verified_never_overwrites_or_deletes(tmp_path):
    src, dst = tmp_path / "src", tmp_path / "dst"
    _tree(src)
    entries = copy_verified(src, dst)
    assert manifest_digest(directory_manifest(dst)) == manifest_digest(entries)
    copy_verified(src, dst)  # idempotent: identical files are skipped
    (dst / "extra.txt").write_text("keep me")
    copy_verified(src, dst)
    assert (dst / "extra.txt").read_text() == "keep me"  # nothing deleted
    (dst / "a.txt").write_text("tampered")
    with pytest.raises(CopyConflict):
        copy_verified(src, dst)
    assert (src / "a.txt").read_text() == "alpha"  # source untouched
    with pytest.raises(CopyConflict):
        copy_verified(src, src / "inside")


def test_inventory(tmp_path):
    _tree(tmp_path / "root")
    count, total = write_inventory(tmp_path / "root", tmp_path / "inv.csv")
    assert (count, total) == (2, 7)
    assert (tmp_path / "inv.csv").read_text().startswith("relative_path,bytes")


def test_registry_verification_statuses(tmp_path):
    root = tmp_path / "art"
    (root / "adapter").mkdir(parents=True)
    (root / "adapter" / "adapter_model.safetensors").write_bytes(b"weights")
    (root / "split.jsonl").write_text("{}\n")
    good = sha256_file(root / "split.jsonl")
    registry = {
        "production_approved": False,
        "artifacts": [
            {
                "logical_id": "a",
                "relative_path": "adapter",
                "kind": "peft_adapter_directory",
                "tier": 0,
                "adapter_model_safetensors_sha256": sha256_file(
                    root / "adapter/adapter_model.safetensors"
                ),
            },
            {
                "logical_id": "s",
                "relative_path": "split.jsonl",
                "kind": "jsonl",
                "tier": 0,
                "sha256": good,
            },
            {
                "logical_id": "bad",
                "relative_path": "split.jsonl",
                "kind": "jsonl",
                "tier": 0,
                "sha256": "0" * 64,
            },
            {
                "logical_id": "u",
                "relative_path": "adapter",
                "kind": "dir",
                "tier": 1,
                "sha256_file_manifest": "FILL_AFTER_RECURSIVE_HASH",
            },
            {"logical_id": "m", "relative_path": "missing", "kind": "dir", "tier": 2},
        ],
    }
    status = {r.logical_id: r.status for r in verify_registry(registry, root)}
    assert status == {
        "a": "verified",
        "s": "verified",
        "bad": "mismatch",
        "u": "present_unpinned",
        "m": "missing",
    }


def test_committed_registry_is_valid_and_honest():
    data = load_registry(REPO / "artifacts/manifests/artifact_registry.json")
    assert data["production_approved"] is False
    ids = {a["logical_id"] for a in data["artifacts"]}
    assert {
        "qwen7b_v3_natural_adapter",
        "qwen1p5b_v3_natural_adapter",
        "bird_internal_holdout_gold",
    } <= ids
    for art in data["artifacts"]:
        # Nothing may claim a verified backup until a restore test has actually been run.
        assert art.get("two_independent_copies_verified", False) is False
        assert art.get("restore_test_passed", False) is False
    json.dumps(data)
