"""Background monitor loop used only with SimulationProvider (DEMO mode)."""

from __future__ import annotations

import logging
import threading
from datetime import UTC, datetime

from app.core.config import Settings
from app.models.incident import IncidentSource
from app.providers.simulation_provider import SimulationProvider
from app.schemas.api import AlertIn
from app.services.remediation_engine import RemediationEngine

logger = logging.getLogger(__name__)


class SimulationMonitor:
    """Ticks simulated metrics and fires synthetic alerts through the real RemediationEngine."""

    def __init__(
        self,
        provider: SimulationProvider,
        engine: RemediationEngine,
        settings: Settings,
    ) -> None:
        self._provider = provider
        self._engine = engine
        self._interval = settings.SIM_TICK_SECONDS
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run, name="simulation-monitor", daemon=True)
        self._thread.start()
        logger.info("SimulationMonitor started (interval=%.1fs)", self._interval)

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=5.0)
            self._thread = None

    def run_once(self) -> None:
        """Advance metrics by one tick and dispatch synthetic alerts for active faults."""
        self._provider.tick()
        now = datetime.now(tz=UTC)

        for svc in self._provider.list_services():
            if not svc.healthy:
                alert = AlertIn(
                    status="firing",
                    labels={
                        "alertname": "DemoServiceDown",
                        "service": svc.name,
                        "severity": "critical",
                    },
                    annotations={
                        "summary": f"[SIM] Service '{svc.name}' is down",
                    },
                    startsAt=now,
                    fingerprint=f"sim-DemoServiceDown-{svc.name}",
                )
                self._engine.handle_alert(alert, source=IncidentSource.SIMULATION)

        if self._provider.disk_usage_ratio() > 0.8:
            usage_pct = round(self._provider.disk_usage_ratio() * 100, 1)
            alert = AlertIn(
                status="firing",
                labels={
                    "alertname": "DemoVolumeNearlyFull",
                    "service": "log-writer",
                    "severity": "warning",
                },
                annotations={
                    "summary": f"[SIM] Demo volume usage at {usage_pct}%",
                },
                startsAt=now,
                fingerprint="sim-DemoVolumeNearlyFull-log-writer",
            )
            self._engine.handle_alert(alert, source=IncidentSource.SIMULATION)

    def _run(self) -> None:
        while not self._stop_event.is_set():
            try:
                self.run_once()
            except Exception:
                logger.exception("SimulationMonitor tick failed")
            self._stop_event.wait(self._interval)
