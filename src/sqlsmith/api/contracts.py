"""Typed request/response contracts. tests/contracts pins the public shape of these models."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SQLRequest(_Strict):
    sql: str = Field(min_length=1, max_length=4000, examples=["SELECT region FROM customers"])


class QuestionRequest(_Strict):
    question: str = Field(min_length=3, max_length=500, examples=["How many customers are there?"])


class Timings(BaseModel):
    generation_ms: float | None = None
    execution_ms: float | None = None
    total_ms: float


class QueryResponse(BaseModel):
    request_id: str
    status: Literal["ok"] = "ok"
    backend: str | None = None
    sql: str
    columns: list[str]
    rows: list[list]
    row_count: int
    truncated: bool
    timings: Timings
    production_approved: Literal[False] = False


class ValidateResponse(BaseModel):
    request_id: str
    valid: Literal[True] = True
    canonical_sql: str
    tables: list[str]
    note: str = (
        "Passed the AST and table policy. Column entitlements are enforced by the "
        "database authorizer at execution time."
    )


class GenerateResponse(BaseModel):
    request_id: str
    backend: str
    sql: str
    policy_allowed: bool
    policy_code: str
    timings: Timings


class SchemaResponse(BaseModel):
    request_id: str
    principal: str
    tenant: str
    schema_ddl: str


class ErrorBody(BaseModel):
    code: str
    message: str


class ErrorResponse(BaseModel):
    request_id: str
    error: ErrorBody
    proposed_sql: str | None = None


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"
    service: str = "sqlsmith"
    version: str
    environment: str
    research_only: Literal[True] = True
    production_approved: Literal[False] = False


class ReadyResponse(BaseModel):
    ready: bool
    backend: dict
    tenants: int
    production_approved: Literal[False] = False
