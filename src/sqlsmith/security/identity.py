"""API-key authentication (research stand-in for OIDC; control IAM-01 remains OPEN).

Only SHA-256 digests of keys are kept in memory. Comparison scans every entry with
``hmac.compare_digest`` so timing does not reveal which key prefix matched.
"""

from __future__ import annotations

import hashlib
import hmac
import secrets
from collections.abc import Iterable, Mapping

MIN_KEY_LENGTH = 24


class IdentityConfigError(ValueError):
    pass


def _digest(key: str) -> bytes:
    return hashlib.sha256(key.encode("utf-8")).digest()


class ApiKeyAuthenticator:
    def __init__(self, subject_to_key: Mapping[str, str]):
        entries: list[tuple[bytes, str]] = []
        seen: set[bytes] = set()
        for subject, key in subject_to_key.items():
            if len(key) < MIN_KEY_LENGTH:
                raise IdentityConfigError(
                    f"API key for {subject!r} must be at least {MIN_KEY_LENGTH} characters"
                )
            digest = _digest(key)
            if digest in seen:
                raise IdentityConfigError("Duplicate API keys are not allowed")
            seen.add(digest)
            entries.append((digest, subject))
        self._entries = tuple(entries)

    @property
    def subjects(self) -> tuple[str, ...]:
        return tuple(subject for _, subject in self._entries)

    def authenticate(self, presented: str | None) -> str | None:
        if not isinstance(presented, str) or not presented:
            return None
        candidate = _digest(presented)
        match: str | None = None
        for digest, subject in self._entries:
            if hmac.compare_digest(candidate, digest):
                match = subject
        return match


def parse_api_keys(raw: str) -> dict[str, str]:
    """Parse ``"alice:key1,bob:key2"``. Keys are never logged."""
    result: dict[str, str] = {}
    for item in filter(None, (part.strip() for part in raw.split(","))):
        subject, sep, key = item.partition(":")
        if not sep or not subject.strip() or not key.strip():
            raise IdentityConfigError("SQLSMITH_API_KEYS entries must look like subject:key")
        result[subject.strip()] = key.strip()
    return result


def generate_demo_keys(subjects: Iterable[str]) -> dict[str, str]:
    """Fresh random keys per process start; used only in local/ci demo mode."""
    return {subject: f"demo-{subject}-{secrets.token_urlsafe(18)}" for subject in subjects}
