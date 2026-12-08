# ADR-003: No schema-existence oracle

**Status:** Accepted (2026-12-08)

## Context

During name resolution SQLite raises `no such column`/`no such table` for missing identifiers, and
the authorizer raises `not authorized` for existing but denied ones. Returning these as different
errors lets any authenticated caller probe for hidden columns (`email`, `salary`) by comparing
responses. That violates metadata minimization (SCHEMA-05, N31 T15).

## Decision

- The executor maps engine errors to internal codes `denied_by_database` and `execution_error`.
- The API collapses both into one public code, `query_rejected`, with one message.
- Gate 1 checks tables against the principal's allowlist **before** any existence check, so
  `table_not_authorized` is identical for hidden and nonexistent tables.
- The audit log keeps the precise internal reason for operators.
- Raw SQLite messages are never returned.

## Consequences

- Callers get a less specific error for typos in column names; the docs explain this.
- `tests/security/test_gates.py::test_unauthorized_and_nonexistent_references_look_identical` guards it.
- Timing side channels are not addressed (out of scope for this research system).
