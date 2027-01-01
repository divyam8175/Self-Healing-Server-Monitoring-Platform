"""SimulationProvider for DEMO mode (e.g. Render without a Docker socket)."""

from __future__ import annotations

import random
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime

from app.core.config import Settings
from app.core.errors import UnknownServiceError
from app.providers.base import ActionResult, HealthResult, RemediationProvider
from app.schemas.api import MetricsPoint, MetricsSeriesOut, MetricsSummaryOut, ServiceOut

_MAX_SERIES_POINTS = 360


@dataclass
class _SimService:
    name: str
    container_name: str
    healthy: bool = True
    permanently_broken: bool = False
    status: str = "running"
    detail: str = "simulated healthy"
    last_checked: datetime = field(default_factory=lambda: datetime.now(tz=UTC))
    logs: deque[str] = field(default_factory=lambda: deque(maxlen=200))


class SimulationProvider(RemediationProvider):
    """Thread-safe in-memory simulation provider. All outputs are marked simulated=True."""

    name = "simulation"
    simulated = True

    def __init__(
        self,
        settings: Settings,
        restart_delay_seconds: float = 1.2,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._lock = threading.Lock()
        self._rng = random.Random(42)  # noqa: S311
        self._restart_delay = restart_delay_seconds
        self._sleep = sleep_fn
        self._disk_usage = 0.35
        self._cpu = 24.0
        self._mem = 48.0
        self._host_disk = 42.0
        self._series: deque[MetricsPoint] = deque(maxlen=_MAX_SERIES_POINTS)
        self._services: dict[str, _SimService] = {}

        now = datetime.now(tz=UTC)
        for target in settings.service_targets:
            svc = _SimService(
                name=target.name,
                container_name=target.container_name,
                last_checked=now,
            )
            svc.logs.append(f"[{now.isoformat()}] INFO [SIM] {target.name} started on :8080")
            self._services[target.name] = svc

        self.tick()

    def _get(self, service: str) -> _SimService:
        svc = self._services.get(service)
        if svc is None:
            raise UnknownServiceError(service)
        return svc

    def ping(self) -> bool:
        return True

    def list_services(self) -> list[ServiceOut]:
        with self._lock:
            return [
                ServiceOut(
                    name=svc.name,
                    container_name=svc.container_name,
                    status=svc.status,
                    healthy=svc.healthy,
                    detail=svc.detail,
                    last_checked=svc.last_checked,
                    simulated=True,
                    permanently_broken=svc.permanently_broken,
                )
                for svc in self._services.values()
            ]

    def check_health(self, service: str) -> HealthResult:
        with self._lock:
            svc = self._get(service)
            svc.last_checked = datetime.now(tz=UTC)
            if svc.healthy:
                return HealthResult(healthy=True, detail="[SIM] HTTP 200 OK", status_code=200)
            return HealthResult(healthy=False, detail=svc.detail, status_code=503)

    def restart_service(self, service: str) -> ActionResult:
        with self._lock:
            svc = self._get(service)
            now = datetime.now(tz=UTC)
            svc.logs.append(f"[{now.isoformat()}] WARN [SIM] restart requested for {svc.name}")
        if self._restart_delay > 0:
            self._sleep(self._restart_delay)
        with self._lock:
            svc = self._get(service)
            now = datetime.now(tz=UTC)
            svc.last_checked = now
            if svc.permanently_broken:
                svc.healthy = False
                svc.status = "crashloop"
                svc.detail = "[SIM] crashed again due to persistent fault"
                svc.logs.append(
                    f"[{now.isoformat()}] ERROR [SIM] {svc.name} exited immediately (fault active)"
                )
                return ActionResult(
                    success=True,
                    message=f"[SIM] Restart attempted for '{svc.name}', but fault persists.",
                    simulated=True,
                )
            svc.healthy = True
            svc.status = "running"
            svc.detail = "[SIM] recovered and healthy"
            svc.logs.append(f"[{now.isoformat()}] INFO [SIM] {svc.name} healthy after restart")
            return ActionResult(
                success=True,
                message=f"[SIM] Service '{svc.name}' restarted.",
                simulated=True,
            )

    def rotate_logs(self, service: str) -> ActionResult:
        with self._lock:
            svc = self._get(service)
            self._disk_usage = 0.30
            now = datetime.now(tz=UTC)
            svc.logs.append(
                f"[{now.isoformat()}] INFO [SIM] demo volume rotated; usage reset to 30%"
            )
            return ActionResult(
                success=True,
                message="[SIM] Demo volume logs rotated; usage reduced to 30%.",
                simulated=True,
            )

    def get_logs(self, service: str, lines: int = 100) -> str:
        with self._lock:
            svc = self._get(service)
            return "\n".join(list(svc.logs)[-max(1, min(lines, 500)) :])

    def break_service(self, service: str) -> None:
        with self._lock:
            svc = self._get(service)
            now = datetime.now(tz=UTC)
            svc.healthy = False
            svc.permanently_broken = False
            svc.status = "exited"
            svc.detail = "[SIM] simulated crash"
            svc.last_checked = now
            svc.logs.append(f"[{now.isoformat()}] ERROR [SIM] {svc.name} crashed (exit code 137)")

    def break_permanently(self, service: str) -> None:
        with self._lock:
            svc = self._get(service)
            now = datetime.now(tz=UTC)
            svc.healthy = False
            svc.permanently_broken = True
            svc.status = "crashloop"
            svc.detail = "[SIM] persistent failure (bad config / missing DB)"
            svc.last_checked = now
            svc.logs.append(
                f"[{now.isoformat()}] ERROR [SIM] {svc.name} fatal startup error: "
                "database connection refused"
            )

    def fill_disk(self) -> float:
        with self._lock:
            self._disk_usage = 0.92
            now = datetime.now(tz=UTC)
            writer = self._services.get("log-writer") or next(iter(self._services.values()))
            writer.logs.append(f"[{now.isoformat()}] WARN [SIM] demo volume usage spiked to 92%")
            return self._disk_usage

    def reset(self) -> None:
        with self._lock:
            now = datetime.now(tz=UTC)
            self._disk_usage = 0.35
            for svc in self._services.values():
                svc.healthy = True
                svc.permanently_broken = False
                svc.status = "running"
                svc.detail = "[SIM] simulated healthy"
                svc.last_checked = now
                svc.logs.append(f"[{now.isoformat()}] INFO [SIM] state reset to healthy")

    def disk_usage_ratio(self) -> float:
        with self._lock:
            return self._disk_usage

    def tick(self) -> MetricsPoint:
        with self._lock:
            now = datetime.now(tz=UTC)
            self._cpu = max(8.0, min(88.0, self._cpu + self._rng.uniform(-4.0, 4.0)))
            self._mem = max(25.0, min(85.0, self._mem + self._rng.uniform(-1.5, 1.5)))
            self._host_disk = max(30.0, min(80.0, self._host_disk + self._rng.uniform(-0.2, 0.2)))
            pt = MetricsPoint(
                ts=now,
                cpu_percent=round(self._cpu, 1),
                memory_percent=round(self._mem, 1),
                disk_percent=round(self._host_disk, 1),
                demo_volume_percent=round(self._disk_usage * 100, 1),
            )
            self._series.append(pt)
            return pt

    def metrics_summary(self) -> MetricsSummaryOut:
        with self._lock:
            latest = self._series[-1] if self._series else None
            up_count = sum(1 for s in self._services.values() if s.healthy)
            return MetricsSummaryOut(
                ts=latest.ts if latest else datetime.now(tz=UTC),
                cpu_percent=latest.cpu_percent if latest else None,
                memory_percent=latest.memory_percent if latest else None,
                disk_percent=latest.disk_percent if latest else None,
                demo_volume_percent=round(self._disk_usage * 100, 1),
                services_up=up_count,
                services_total=len(self._services),
                simulated=True,
            )

    def metrics_series(self, minutes: int = 30) -> MetricsSeriesOut:
        cutoff = datetime.now(tz=UTC).timestamp() - minutes * 60
        with self._lock:
            points = [pt for pt in self._series if pt.ts.timestamp() >= cutoff]
        return MetricsSeriesOut(minutes=minutes, points=points, simulated=True)
