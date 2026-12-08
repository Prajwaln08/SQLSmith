"""The Hugging Face Space bundle stays self-consistent and locked to the public demo env."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _deploy_module():
    spec = importlib.util.spec_from_file_location(
        "deploy_hf_space", ROOT / "scripts" / "deploy_hf_space.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_space_bundle_contains_only_what_the_image_needs(tmp_path):
    out = _deploy_module().assemble(tmp_path / "space")
    top = sorted(p.name for p in out.iterdir())
    assert top == ["Dockerfile", "LICENSE", "README.md", "pyproject.toml", "src"]
    assert not list(out.rglob("__pycache__"))
    assert (out / "src" / "sqlsmith" / "api" / "static" / "index.html").is_file()


def test_space_card_and_dockerfile_agree():
    card = (ROOT / "deployment" / "huggingface" / "README.md").read_text()
    dockerfile = (ROOT / "deployment" / "docker" / "Dockerfile.demo").read_text()
    assert "sdk: docker" in card and "app_port: 8077" in card
    assert "SQLSMITH_PORT=8077" in dockerfile and "EXPOSE 8077" in dockerfile
    assert "SQLSMITH_ENV=demo" in dockerfile and "SQLSMITH_BACKEND=mock" in dockerfile
    assert "SQLSMITH_API_KEYS" not in dockerfile


def test_render_blueprint_uses_the_locked_demo_image():
    blueprint = (ROOT / "render.yaml").read_text()
    assert "dockerfilePath: ./deployment/docker/Dockerfile.demo" in blueprint
    assert "plan: free" in blueprint and "healthCheckPath: /health" in blueprint
    assert "SQLSMITH_API_KEYS" not in blueprint
