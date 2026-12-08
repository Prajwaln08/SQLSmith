"""Principals, tenants and table/column grants (control IDs IAM-01, SCHEMA-05).

The trusted gateway decides which database and columns a caller may touch. A tenant ID sent by
the caller is never the source of authority: it must *match* the tenant bound to the principal.
In production these mappings must come from a verified IAM/entitlement service (still open).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

import yaml

from sqlsmith.fixtures import DEMO_ENTITLEMENTS


class EntitlementError(ValueError):
    pass


@dataclass(frozen=True)
class Principal:
    subject: str
    tenant: str
    grants: Mapping[str, frozenset[str]]
    """Lower-case table name -> lower-case column names the principal may read."""

    def can_read_table(self, table: str) -> bool:
        return table.lower() in self.grants

    def can_read_column(self, table: str, column: str) -> bool:
        cols = self.grants.get(table.lower())
        return cols is not None and column.lower() in cols


@dataclass(frozen=True)
class EntitlementStore:
    principals: Mapping[str, Principal]
    tenant_databases: Mapping[str, Path]

    def principal(self, subject: str) -> Principal | None:
        return self.principals.get(subject)

    def database_for(self, principal: Principal) -> Path:
        try:
            return self.tenant_databases[principal.tenant]
        except KeyError as exc:  # misconfiguration: fail closed
            raise EntitlementError(f"No database bound for tenant {principal.tenant!r}") from exc

    @classmethod
    def from_mapping(
        cls, raw: Mapping[str, Mapping], tenant_databases: Mapping[str, Path]
    ) -> EntitlementStore:
        principals: dict[str, Principal] = {}
        for subject, spec in raw.items():
            if not isinstance(spec, Mapping) or "tenant" not in spec or "tables" not in spec:
                raise EntitlementError(f"Principal {subject!r} needs 'tenant' and 'tables'")
            tenant = str(spec["tenant"])
            if tenant not in tenant_databases:
                raise EntitlementError(
                    f"Principal {subject!r} references unknown tenant {tenant!r}"
                )
            grants = {
                str(table).lower(): frozenset(str(c).lower() for c in columns)
                for table, columns in dict(spec["tables"]).items()
            }
            if not grants or any(not cols for cols in grants.values()):
                raise EntitlementError(f"Principal {subject!r} has an empty grant")
            principals[str(subject)] = Principal(
                subject=str(subject), tenant=tenant, grants=MappingProxyType(grants)
            )
        return cls(
            principals=MappingProxyType(principals),
            tenant_databases=MappingProxyType(dict(tenant_databases)),
        )

    @classmethod
    def from_yaml(cls, path: Path, tenant_databases: Mapping[str, Path]) -> EntitlementStore:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
        return cls.from_mapping(data.get("principals", {}), tenant_databases)

    @classmethod
    def demo(cls, tenant_databases: Mapping[str, Path]) -> EntitlementStore:
        return cls.from_mapping(DEMO_ENTITLEMENTS, tenant_databases)
