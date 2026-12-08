"""Backend-agnostic inference contract. The API never knows whether SQL came from Qwen or a mock."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


class GenerationError(RuntimeError):
    """The backend could not propose SQL. ``code`` is stable and safe to return to callers."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class Generation:
    raw_output: str
    sql: str
    latency_ms: float
    prompt_tokens: int | None = None
    output_tokens: int | None = None


@runtime_checkable
class SQLGenerator(Protocol):
    name: str

    @property
    def ready(self) -> bool: ...

    def describe(self) -> dict: ...

    def generate(self, question: str, schema_ddl: str) -> Generation: ...
