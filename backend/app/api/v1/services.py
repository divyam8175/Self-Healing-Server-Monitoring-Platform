"""Monitored services inspection, logs, and manual restart endpoints."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query

from app.api.v1.deps import get_engine, get_provider, get_settings
from app.core.config import Settings
from app.core.errors import UnknownServiceError
from app.core.security import require_admin
from app.models.incident import IncidentSource
from app.providers.base import RemediationProvider
from app.schemas.api import AlertIn, ServiceLogsOut, ServiceOut
from app.services.remediation_engine import RemediationEngine

router = APIRouter(prefix="/services", tags=["services"])


@router.get("", response_model=list[ServiceOut])
def list_services(provider: RemediationProvider = Depends(get_provider)) -> list[ServiceOut]:
    return provider.list_services()


@router.get(
    "/{name}/logs",
    response_model=ServiceLogsOut,
    dependencies=[Depends(require_admin)],
)
def get_service_logs(
    name: str,
    lines: int = Query(default=100, ge=1, le=500),
    provider: RemediationProvider = Depends(get_provider),
    settings: Settings = Depends(get_settings),
) -> ServiceLogsOut:
    if name not in settings.service_map:
        raise UnknownServiceError(name)
    logs = provider.get_logs(name, lines=lines)
    return ServiceLogsOut(service=name, logs=logs, simulated=provider.simulated)


@router.post(
    "/{name}/restart",
    dependencies=[Depends(require_admin)],
)
def manual_restart(
    name: str,
    settings: Settings = Depends(get_settings),
    engine: RemediationEngine = Depends(get_engine),
) -> dict[str, object]:
    if name not in settings.service_map:
        raise UnknownServiceError(name)
    now = datetime.now(tz=UTC)
    alert = AlertIn(
        status="firing",
        labels={"alertname": "DemoServiceDown", "service": name, "severity": "info"},
        annotations={"summary": f"Manual restart requested for '{name}'"},
        startsAt=now,
        fingerprint=f"manual-restart-{name}-{int(now.timestamp())}",
    )
    incident_id = engine.handle_alert(
        alert, source=IncidentSource.MANUAL, override_action="restart"
    )
    return {"service": name, "incident_id": incident_id, "status": "processed"}
