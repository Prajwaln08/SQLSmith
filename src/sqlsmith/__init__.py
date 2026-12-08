"""SQLSmith: privacy-first text-to-SQL research system.

The language model only *proposes* SQL. Every proposal is treated as untrusted and must pass
an AST policy, per-principal table/column entitlements, and a read-only database authorizer
before anything is executed.

Production status: NO-GO. See docs/SECURITY_MODEL.md for the nine open control categories.
"""

__version__ = "0.7.0"

PRODUCTION_APPROVED = False
"""Hard-coded. Changing it requires the evidence listed in docs/SECURITY_MODEL.md, not a flag."""
