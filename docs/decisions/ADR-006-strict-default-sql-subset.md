# ADR-006: Strict default SQL subset

**Status:** Accepted (2026-12-08)

## Context

The research gateways disagreed. N32 allowed UNION and CTEs but rejected qualified tables. N33/N34
rejected UNION, CTEs and comments with a regex but allowed `main.customers`. The package needs
one documented default.

## Decision

`SqlPolicy()` defaults to the strict N33/N34 subset, implemented with the parser:

- exactly one statement; a single trailing `;` is tolerated (common in model output);
- `SELECT` root only; **UNION/INTERSECT/EXCEPT and WITH rejected by default**, opt-in via
  `SqlPolicy(allow_set_operations=True, allow_ctes=True)`. Table entitlements apply inside every
  branch and CTE either way, and recursive CTEs are always denied by the authorizer;
- comments rejected (sqlglot token comments);
- **all schema/database-qualified tables rejected**, including `main.` (tighter than N34);
- functions unknown to sqlglot allowed only from a short list. Known functions still pass the DB
  function allowlist;
- max 4,000 characters (requests and policy).

## Consequences

- Some valid Spider/BIRD queries (INTERSECT/EXCEPT, CTEs) are refused by default. Enable the
  flags deliberately for evaluation-style workloads.
- Divergence from N34's `qualified_main` case is documented in
  [MIGRATION_AUDIT.md](../MIGRATION_AUDIT.md). The DB-layer test still shows `main.` would be safe.
