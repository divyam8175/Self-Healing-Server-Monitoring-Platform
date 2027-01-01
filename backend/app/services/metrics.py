"""Prometheus metrics exported by the backend at /metrics."""

from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram

RECOVERIES_TOTAL = Counter(
    "selfheal_recoveries_total",
    "Total number of remediation outcomes.",
    ["result"],
)

RECOVERY_DURATION_SECONDS = Histogram(
    "selfheal_recovery_duration_seconds",
    "Time from incident start to verified recovery in seconds.",
    buckets=(2, 5, 10, 20, 30, 45, 60, 90, 120, 180, 300),
)

OPEN_INCIDENTS = Gauge(
    "selfheal_open_incidents",
    "Number of currently open, remediating, or escalated incidents.",
)
