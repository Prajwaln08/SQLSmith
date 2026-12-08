"""Assemble the public demo as a Hugging Face Docker Space and (optionally) upload it.

    python scripts/deploy_hf_space.py --out /tmp/sqlsmith-space           # assemble only
    HF_TOKEN=... python scripts/deploy_hf_space.py --space USER/sqlsmith   # assemble + deploy

The Space contains only what the image needs: the Space card from deployment/huggingface/,
deployment/docker/Dockerfile.demo (as Dockerfile), pyproject.toml, LICENSE and src/. It runs
with SQLSMITH_ENV=demo, which the gateway locks to the mock backend and synthetic data. The token is read from
the HF_TOKEN environment variable only and is never printed. Uploading needs huggingface_hub.
"""

from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPACE_DIR = ROOT / "deployment" / "huggingface"
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", ".DS_Store")


def assemble(out: Path) -> Path:
    if out.exists() and any(out.iterdir()):
        raise SystemExit(f"refusing to write into non-empty directory: {out}")
    out.mkdir(parents=True, exist_ok=True)
    shutil.copy2(SPACE_DIR / "README.md", out / "README.md")
    shutil.copy2(ROOT / "deployment" / "docker" / "Dockerfile.demo", out / "Dockerfile")
    shutil.copy2(ROOT / "pyproject.toml", out / "pyproject.toml")
    shutil.copy2(ROOT / "LICENSE", out / "LICENSE")
    shutil.copytree(ROOT / "src", out / "src", ignore=IGNORE)
    return out


def deploy(folder: Path, space: str, revision_note: str) -> str:
    token = os.environ.get("HF_TOKEN", "").strip()
    if not token:
        raise SystemExit("HF_TOKEN is not set")
    from huggingface_hub import HfApi

    api = HfApi(token=token)
    api.create_repo(space, repo_type="space", space_sdk="docker", exist_ok=True)
    api.upload_folder(
        repo_id=space,
        repo_type="space",
        folder_path=folder,
        commit_message=f"Deploy SQLSmith {revision_note}".strip(),
        delete_patterns=["src/**"],  # drop source files that no longer exist in the repo
    )
    owner, name = space.split("/", 1)
    return f"https://huggingface.co/spaces/{space}  (app: https://{owner}-{name}.hf.space/)".lower()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--space", help="Space id, e.g. USER/sqlsmith; omit to only assemble")
    parser.add_argument("--out", type=Path, help="assemble into this (empty) directory")
    parser.add_argument("--revision", default="", help="label for the Space commit message")
    args = parser.parse_args(argv)
    if not args.space and not args.out:
        parser.error("give --space to deploy and/or --out to assemble")
    if args.space and args.space.count("/") != 1:
        parser.error("--space must look like OWNER/NAME")

    with tempfile.TemporaryDirectory(prefix="sqlsmith-space-") as tmp:
        folder = assemble(args.out or Path(tmp) / "space")
        print(f"assembled Space files in {folder}")
        if args.space:
            print(f"deployed: {deploy(folder, args.space, args.revision)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
