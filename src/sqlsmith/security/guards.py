"""In-process rate limiting and admission control (from Notebook 28).

These are per-process research controls, NOT a distributed security boundary (control NET-04 and
CAP-08 remain open). A multi-replica deployment needs a shared limiter at the ingress.
"""

from __future__ import annotations

from collections.abc import Callable
from threading import BoundedSemaphore, Lock
from time import monotonic


class TokenBucket:
    def __init__(self, burst: int, per_second: float, clock: Callable[[], float] = monotonic):
        if burst < 1 or per_second <= 0:
            raise ValueError("Invalid rate settings")
        self.burst = float(burst)
        self.rate = float(per_second)
        self._clock = clock
        self._lock = Lock()
        self._state: dict[str, tuple[float, float]] = {}

    def allow(self, identity: str) -> bool:
        with self._lock:
            now = self._clock()
            tokens, last = self._state.get(identity, (self.burst, now))
            tokens = min(self.burst, tokens + max(0.0, now - last) * self.rate)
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
