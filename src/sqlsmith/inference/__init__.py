from __future__ import annotations

from sqlsmith.artifacts.resolver import artifact_path
from sqlsmith.config import Settings
from sqlsmith.inference.interfaces import SQLGenerator
from sqlsmith.inference.mock_backend import MockBackend


def build_generator(settings: Settings) -> SQLGenerator:
    if settings.backend == "mock":
        return MockBackend()
    from sqlsmith.inference.qwen_peft_backend import QwenPeftBackend

    adapter = settings.adapter_dir
    if adapter is None:
        if settings.artifact_root is None:
            raise RuntimeError(
                "Set SQLSMITH_ADAPTER_DIR or SQLSMITH_ARTIFACT_ROOT for the qwen backend"
            )
        adapter = artifact_path(settings.adapter_rel, settings.artifact_root)
    assert settings.expected_adapter_sha256 is not None  # enforced by Settings.validate()
    return QwenPeftBackend(settings.model_id, adapter, settings.expected_adapter_sha256)
