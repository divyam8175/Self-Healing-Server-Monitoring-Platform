"""Abstract RemediationProvider interface and result dataclasses."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.schemas.api import MetricsSeriesOut, MetricsSummaryOut, ServiceOut


@dataclass(frozen=True)
class HealthResult:
    healthy: bool
    detail: str
    status_code: int | None = None


@dataclass(frozen=True)
class ActionResult:
    success: bool
    message: str
    error: str | None = None
    simulated: bool = False


class RemediationProvider(ABC):
    """Unified interface implemented by DockerProvider and SimulationProvider."""

    name: str
    simulated: bool

    @abstractmethod
    def ping(self) -> bool:
        """Return True if the backing runtime is reachable."""

    @abstractmethod
    def list_services(self) -> list[ServiceOut]:
        """Return current health status for all configured services."""

    @abstractmethod
    def check_health(self, service: str) -> HealthResult:
        """Verify health of a single monitored service."""

    @abstractmethod
    def restart_service(self, service: str) -> ActionResult:
        """Restart or start a crashed service."""

    @abstractmethod
    def rotate_logs(self, service: str) -> ActionResult:
        """Rotate logs / clean filler files inside the dedicated demo volume."""

    @abstractmethod
    def get_logs(self, service: str, lines: int = 100) -> str:
        """Return recent log lines for the given service."""

    @abstractmethod
    def metrics_summary(self) -> MetricsSummaryOut:
        """Return latest aggregate CPU, memory, disk, and service metrics."""

    @abstractmethod
    def metrics_series(self, minutes: int = 30) -> MetricsSeriesOut:
        """Return time-series metrics for the requested window."""
