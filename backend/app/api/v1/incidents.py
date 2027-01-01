"""Incidents listing, detail timeline, and manual resolution endpoints."""

from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.v1.deps import get_db
from app.core.errors import NotFoundError
from app.core.security import require_admin
from app.models.incident import IncidentStatus
from app.schemas.api import IncidentDetailOut, IncidentListOut, IncidentOut
from app.services.incident_service import (
    add_event,
    count_active_incidents,
    get_incident_detail,
    list_incidents,
)
from app.services.metrics import OPEN_INCIDENTS

router = APIRouter(prefix="/incidents", tags=["incidents"])


@router.get("", response_model=IncidentListOut)
def get_incidents(
    status: str | None = Query(default=None, max_length=32),
    service: str | None = Query(default=None, max_length=128),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> IncidentListOut:
    items, total = list_incidents(db, status=status, service=service, limit=limit, offset=offset)
    return IncidentListOut(
        items=[IncidentOut.model_validate(item) for item in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/{incident_id}", response_model=IncidentDetailOut)
def get_incident(incident_id: int, db: Session = Depends(get_db)) -> IncidentDetailOut:
    incident = get_incident_detail(db, incident_id)
    if incident is None:
        raise NotFoundError(f"Incident {incident_id} not found.")
    return IncidentDetailOut.model_validate(incident)


@router.post(
    "/{incident_id}/resolve",
    response_model=IncidentDetailOut,
    dependencies=[Depends(require_admin)],
)
def resolve_incident(incident_id: int, db: Session = Depends(get_db)) -> IncidentDetailOut:
    incident = get_incident_detail(db, incident_id)
    if incident is None:
        raise NotFoundError(f"Incident {incident_id} not found.")
    now = datetime.now(tz=UTC)
    incident.status = IncidentStatus.RESOLVED
    incident.resolved_at = now
    add_event(db, incident, "note", "Incident manually marked resolved by admin.", ts=now)
    db.commit()
    OPEN_INCIDENTS.set(count_active_incidents(db))
    refreshed = get_incident_detail(db, incident_id)
    assert refreshed is not None
    return IncidentDetailOut.model_validate(refreshed)
