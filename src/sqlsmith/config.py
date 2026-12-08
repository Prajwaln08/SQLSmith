"""Runtime configuration, read once from environment variables.

Every setting has a safe default for a laptop: mock backend, synthetic fixtures, loopback only.
Variable names follow the contract in docs/SQLSmith_COMPLETE_PROJECT_HANDOFF_LOCAL_COLAB_CLAUDE.md §7.3.
"""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from sqlsmith import PRODUCTION_APPROVED

KNOWN_ENVS = frozenset({"local", "ci", "colab", "staging", "demo"})
KNOWN_BACKENDS = frozenset({"mock", "qwen"})
DEMO_ENVS = frozenset({"local", "ci", "demo"})
"""Environments where auto-generated demo credentials and the demo UI are allowed."""
PUBLIC_DEMO_ENV = "demo"
"""Hosted public showcase (e.g. a Hugging Face Space). Locked to the mock backend, the built-in
synthetic tenants and per-process demo keys; it can never carry real credentials or data."""

DEFAULT_MODEL_ID = "Qwen/Qwen2.5-Coder-7B-Instruct"
DEFAULT_ADAPTER_REL = "models/sft_v3/V3-02/main_400/best_adapter"


class ConfigError(RuntimeError):
    """Raised when the configuration is unsafe or inconsistent. The service refuses to start."""


def _bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    value = raw.strip().lower()
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off"}:
        return False
    raise ConfigError(f"{name} must be a boolean, got {raw!r}")


def _int(name: str, default: int, minimum: int, maximum: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer") from exc
    if not minimum <= value <= maximum:
        raise ConfigError(f"{name} must be between {minimum} and {maximum}")
    return value


def _float(name: str, default: float, minimum: float, maximum: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        value = float(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be a number") from exc
    if not minimum <= value <= maximum:
        raise ConfigError(f"{name} must be between {minimum} and {maximum}")
    return value


def _path(name: str) -> Path | None:
    raw = os.environ.get(name, "").strip()
    return Path(raw).expanduser().resolve() if raw else None


@dataclass(frozen=True)
class Settings:
    env: str = "local"
    backend: str = "mock"

    # Network. The service binds to loopback unless a public listener is explicitly enabled.
    host: str = "127.0.0.1"
    port: int = 8077
    enable_public_listener: bool = False

    # Artifacts and model (only used by the qwen backend).
    artifact_root: Path | None = None
    model_id: str = DEFAULT_MODEL_ID
    adapter_rel: str = DEFAULT_ADAPTER_REL
    adapter_dir: Path | None = None
    expected_adapter_sha256: str | None = None

    # Data plane: synthetic SQLite fixtures and entitlements.
    fixture_dir: Path = field(
        default_factory=lambda: Path(tempfile.gettempdir()) / "sqlsmith-fixtures"
    )
    entitlements_file: Path | None = None

    # Identity. Format: "subject:key,subject:key". Empty in local/ci => random demo keys.
    api_keys: str = ""

    # Guardrails.
    rate_burst: int = 12
    rate_per_second: float = 4.0
    max_concurrency: int = 4
    max_rows: int = 50
    max_output_bytes: int = 64_000
    query_deadline_ms: float = 1500.0
    max_question_chars: int = 500

    # Audit / UI.
    audit_path: Path | None = None
    enable_demo_ui: bool = True

    @property
    def production_approved(self) -> bool:
        return PRODUCTION_APPROVED

    @property
    def demo_mode(self) -> bool:
        """Demo credentials + UI are only ever available in local/ci/demo environments."""
        return self.env in DEMO_ENVS

    @property
    def public_demo(self) -> bool:
        return self.env == PUBLIC_DEMO_ENV

    def validate(self) -> Settings:
        if self.env == "production":
            raise ConfigError(
                "SQLSmith is NOT production approved (PRODUCTION_NO_GO). "
                "See docs/SECURITY_MODEL.md for the open control categories."
            )
        if self.env not in KNOWN_ENVS:
            raise ConfigError(f"SQLSMITH_ENV must be one of {sorted(KNOWN_ENVS)}")
        if self.backend not in KNOWN_BACKENDS:
            raise ConfigError(f"SQLSMITH_BACKEND must be one of {sorted(KNOWN_BACKENDS)}")
        if self.backend == "mock" and self.env not in (DEMO_ENVS | {"colab"}):
            raise ConfigError(
                "The mock backend is only allowed in local, ci, demo or colab environments"
            )
        if self.public_demo and (
            self.backend != "mock" or self.api_keys or self.entitlements_file is not None
        ):
            raise ConfigError(
                "SQLSMITH_ENV=demo is a public showcase: it requires the mock backend, the "
                "built-in synthetic tenants and no SQLSMITH_API_KEYS or SQLSMITH_ENTITLEMENTS_FILE"
            )
        if not self.demo_mode and not self.api_keys:
            raise ConfigError("SQLSMITH_API_KEYS is required outside local/ci environments")
        if self.expected_adapter_sha256 is not None and (
            len(self.expected_adapter_sha256) != 64
            or any(c not in "0123456789abcdef" for c in self.expected_adapter_sha256)
        ):
            raise ConfigError(
                "SQLSMITH_EXPECTED_ADAPTER_SHA256 must be 64 lowercase hex characters"
            )
        if self.backend == "qwen" and not self.expected_adapter_sha256:
            raise ConfigError("The qwen backend requires a pinned SQLSMITH_EXPECTED_ADAPTER_SHA256")
        return self

    @classmethod
    def from_env(cls) -> Settings:
        if _bool("SQLSMITH_PRODUCTION_APPROVED", False):
            raise ConfigError(
                "SQLSMITH_PRODUCTION_APPROVED cannot be enabled by configuration; "
                "production approval requires independent evidence (PRODUCTION_NO_GO)."
            )
        fixture_dir = _path("SQLSMITH_FIXTURE_DIR")
        expected = os.environ.get("SQLSMITH_EXPECTED_ADAPTER_SHA256", "").strip().lower() or None
        return cls(
            env=os.environ.get("SQLSMITH_ENV", "local").strip().lower(),
            backend=os.environ.get("SQLSMITH_BACKEND", "mock").strip().lower(),
            host=os.environ.get("SQLSMITH_HOST", "127.0.0.1").strip(),
            port=_int("SQLSMITH_PORT", 8077, 1, 65535),
            enable_public_listener=_bool("SQLSMITH_ENABLE_PUBLIC_LISTENER", False),
            artifact_root=_path("SQLSMITH_ARTIFACT_ROOT"),
            model_id=os.environ.get("SQLSMITH_MODEL_ID", DEFAULT_MODEL_ID).strip(),
            adapter_rel=os.environ.get("SQLSMITH_ADAPTER_REL", DEFAULT_ADAPTER_REL).strip(),
            adapter_dir=_path("SQLSMITH_ADAPTER_DIR"),
            expected_adapter_sha256=expected,
            fixture_dir=fixture_dir or Path(tempfile.gettempdir()) / "sqlsmith-fixtures",
            entitlements_file=_path("SQLSMITH_ENTITLEMENTS_FILE"),
            api_keys=os.environ.get("SQLSMITH_API_KEYS", "").strip(),
            rate_burst=_int("SQLSMITH_RATE_BURST", 12, 1, 10_000),
            rate_per_second=_float("SQLSMITH_RATE_PER_SECOND", 4.0, 0.01, 10_000.0),
            max_concurrency=_int("SQLSMITH_MAX_CONCURRENCY", 4, 1, 256),
            max_rows=_int("SQLSMITH_MAX_ROWS", 50, 1, 10_000),
            max_output_bytes=_int("SQLSMITH_MAX_OUTPUT_BYTES", 64_000, 1_024, 10_000_000),
            query_deadline_ms=_float("SQLSMITH_QUERY_DEADLINE_MS", 1500.0, 1.0, 60_000.0),
            audit_path=_path("SQLSMITH_AUDIT_PATH"),
            enable_demo_ui=_bool("SQLSMITH_ENABLE_DEMO_UI", True),
        ).validate()


def is_loopback(host: str) -> bool:
    return host in {"127.0.0.1", "::1", "localhost"}
