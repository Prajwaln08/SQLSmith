# ADR-001: Two independent SQL gates

**Status:** Accepted (2026-12-08)

## Context

Model output, questions and caller SQL are untrusted. Prompt injection (N31 T04) and unsafe or
multi-statement SQL (T05) are the main threats. One text-level check is brittle: regexes miss
constructs, parsers disagree with the engine, and column-level checks need alias and `*`
resolution that only the database does reliably.

## Decision

Every query passes two layers that do not share code:

1. **AST policy** (`security/sql_policy.py`, sqlglot): one `SELECT`, no forbidden nodes,
   comments or unknown functions, no qualified tables, entitled tables only. Returns canonical SQL.
2. **Database authorizer** (`execution/sqlite_readonly.py`): a `mode=ro` + `query_only` connection
   and a deny-by-default `set_authorizer` that checks every table **and column** read and every
   function call, with deadline/row/byte budgets.

Gate 2 executes Gate 1's canonical SQL. Column entitlements are enforced only in Gate 2.

## Consequences

- If Gate 1 is bypassed, Gate 2 still denies the access. Tests run Gate 2 alone to prove it.
- Column checks inherit SQLite's own name resolution (aliases, `*`, subqueries, ORDER/GROUP BY).
- This is SQLite-specific. PostgreSQL needs roles, grants and RLS as the equivalent of Gate 2 (open, DB-02).
- `/v1/validate` can only report Gate 1. Column violations surface at execution.
