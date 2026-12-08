"""Prometheus metrics, one registry per app instance (no cross-test leakage)."""

from __future__ import annotations

from prometheus_client import CollectorRegistry, Counter, Histogram


class Metrics:
    def __init__(self) -> None:
        self.registry = CollectorRegistry()
        self.requests = Counter(
            "sqlsmith_requests_total",
            "Requests by route and outcome reason",
            ["route", "reason"],
            registry=self.registry,
        )
        self.latency = Histogram(
            "sqlsmith_request_duration_seconds",
            "End-to-end request latency",
            ["route"],
            registry=self.registry,
            buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30),
        )
        self.generation = Histogram(
            "sqlsmith_generation_duration_seconds",
            "Model generation latency",
            ["backend"],
            registry=self.registry,
            buckets=(0.001, 0.01, 0.1, 0.5, 1, 2, 4, 8, 16, 32),
        )
