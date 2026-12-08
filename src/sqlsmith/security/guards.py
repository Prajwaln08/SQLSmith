"""In-process rate limiting and admission control (from Notebook 28).

These are per-process research controls, NOT a distributed security boundary (control NET-04 and
CAP-08 remain open). A multi-replica deployment needs a shared limiter at the ingress.
"""

from __future__ import annotations

from collections.abc import Callable
from threading import BoundedSemaphore, Lock
from time import monotonic


class TokenBucket:
    """Per-identity token buckets.

    ``max_identities`` bounds memory when identities come from the network (e.g. visitor
    addresses). When the table is full, identities whose bucket has refilled are forgotten (they
    would start full anyway); if none has, new identities are refused until some refill.
    """

    def __init__(
        self,
        burst: int,
        per_second: float,
        clock: Callable[[], float] = monotonic,
        max_identities: int | None = None,
    ):
        if burst < 1 or per_second <= 0:
            raise ValueError("Invalid rate settings")
        if max_identities is not None and max_identities < 1:
            raise ValueError("max_identities must be >= 1")
        self.burst = float(burst)
        self.rate = float(per_second)
        self.max_identities = max_identities
        self._clock = clock
        self._lock = Lock()
        self._state: dict[str, tuple[float, float]] = {}

    def _refilled(self, tokens: float, last: float, now: float) -> float:
        return min(self.burst, tokens + max(0.0, now - last) * self.rate)

    def __len__(self) -> int:
        return len(self._state)

    def allow(self, identity: str) -> bool:
        with self._lock:
            now = self._clock()
            if (
                identity not in self._state
                and self.max_identities is not None
                and len(self._state) >= self.max_identities
            ):
                self._state = {
                    k: v for k, v in self._state.items() if self._refilled(*v, now) < self.burst
                }
                if len(self._state) >= self.max_identities:
                    return False
            tokens, last = self._state.get(identity, (self.burst, now))
            tokens = self._refilled(tokens, last, now)
            if tokens < 1:
                self._state[identity] = (tokens, now)
                return False
            self._state[identity] = (tokens - 1, now)
            return True


class CapacityGate:
    """Non-blocking admission: when full, reject fast (HTTP 503) instead of queueing unboundedly."""

    def __init__(self, capacity: int):
        if capacity < 1:
            raise ValueError("capacity must be >= 1")
        self.capacity = capacity
        self._gate = BoundedSemaphore(capacity)

    def acquire(self) -> bool:
        return self._gate.acquire(blocking=False)

    def release(self) -> None:
        self._gate.release()
