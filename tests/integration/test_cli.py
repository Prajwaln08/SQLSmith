import json
from pathlib import Path

from sqlsmith.cli import main

REPO = Path(__file__).resolve().parents[2]


def test_demo_runs_end_to_end(capsys):
    assert main(["demo"]) == 0
    out = capsys.readouterr().out
    assert "ALLOW How many customers are there?" in out
    assert "DENY  Show customer emails" in out
    assert "HTTP 403 tenant_mismatch" in out
    assert "PRODUCTION_NO_GO" in out


def test_fixtures_command(tmp_path, capsys):
    assert main(["fixtures", "--out", str(tmp_path)]) == 0
    assert (tmp_path / "alpha.sqlite").is_file() and (tmp_path / "beta.sqlite").is_file()


def test_artifact_commands(tmp_path, capsys):
    root = tmp_path / "root"
    (root / "models/sft_v3/V3-02/main_400/best_adapter").mkdir(parents=True)
    (root / "models/sft_v3/V3-02/main_400/best_adapter/adapter_model.safetensors").write_bytes(b"w")

    assert main(["artifacts", "inventory", str(root), "--out", str(tmp_path / "inv.csv")]) == 0
    assert main(["artifacts", "manifest", str(root)]) == 0
    assert "manifest_sha256:" in capsys.readouterr().out

    unpinned = tmp_path / "registry.json"
    unpinned.write_text(
        json.dumps(
            {
                "production_approved": False,
                "artifacts": [
                    {
                        "logical_id": "qwen7b_v3_natural_adapter",
                        "relative_path": "models/sft_v3/V3-02/main_400/best_adapter",
                        "kind": "peft_adapter_directory",
                        "tier": 0,
                        "sha256_file_manifest": "FILL_AFTER_RECURSIVE_HASH",
                    }
                ],
            }
        )
    )
    assert main(["artifacts", "verify", "--root", str(root), "--registry", str(unpinned)]) == 0
    out = capsys.readouterr().out
    assert "present_unpinned  qwen7b_v3_natural_adapter" in out
    assert '"mismatch": 0' in out

    # The real registry pins V3-02, so a fake adapter in its place must be caught.
    registry = REPO / "artifacts/manifests/artifact_registry.json"
    assert main(["artifacts", "verify", "--root", str(root), "--registry", str(registry)]) == 1
    assert "mismatch" in capsys.readouterr().out

    assert main(["artifacts", "copy", str(root), str(tmp_path / "copy")]) == 0
    assert "copied+verified 1 files" in capsys.readouterr().out
