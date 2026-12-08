"""Frozen prompt contract used for V3 training (N22), holdout evaluation (N24) and serving (N25/N27).

Changing a single character here changes the input distribution the selected adapters were
trained and evaluated on. tests/unit/test_prompt.py pins the SHA-256 of the system prompt so
that any change is deliberate and reviewed.
"""

from __future__ import annotations

import re

SYSTEM_PROMPT = (
    "You are an expert text-to-SQL assistant. Generate exactly one valid SQLite SELECT query. "
    "Use only the tables and columns in the schema. Return SQL only, without markdown or explanation."
)
PROMPT_TEMPLATE_ID = "notebook24_full_schema_ddl_with_evidence_v1"
MAX_NEW_TOKENS = 256
PROMPT_CONTEXT_LIMIT = 8192


def make_messages(schema_ddl: str, question: str, evidence: str | None = None) -> list[dict]:
    user = f"Schema:\n{schema_ddl}\n\nQuestion: {question}"
    if evidence and evidence.strip():
        user += f"\n\nEvidence: {evidence.strip()}"
    return [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": user}]


_FENCE = re.compile(r"```(?:sql|sqlite)?\s*(.*?)```", re.IGNORECASE | re.DOTALL)


def extract_sql(raw: str) -> str:
    """Minimal, predictable cleanup of model output: unwrap a markdown fence if present.

    No repair or rewriting happens here: whatever comes out still goes through the full policy.
    """
    text = (raw or "").strip()
    match = _FENCE.search(text)
    if match:
        text = match.group(1).strip()
    return text
