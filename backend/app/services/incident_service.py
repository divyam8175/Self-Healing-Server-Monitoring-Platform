"""Incident lifecycle helpers and aggregate recovery statistics."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.models.incident import (
    Incident,
    IncidentEvent,
    IncidentStatus,
    Ticket,
)

ACTIVE_STATUSES = (
    IncidentStatus.OPEN,
    IncidentStatus.REMEDIATING,
    IncidentStatus.ESCALATED,
)


def _aware(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


def find_active_by_fingerprint(db: Session, fingerprint: str) -> Incident | None:
    stmt = (
        select(Incident)
        .where(
            Incident.fingerprint == fingerprint,
            Incident.status.in_([s.value for s in ACTIVE_STATUSES]),
        )
        .order_by(Incident.id.desc())
        .limit(1)
    )
    return db.scalars(stmt).first()


def find_latest_by_fingerprint(db: Session, fingerprint: str) -> Incident | None:
    stmt = (
        select(Incident)
        .where(Incident.fingerprint == fingerprint)
        .order_by(Incident.id.desc())
        .limit(1)
    )
    return db.scalars(stmt).first()


def get_or_create_incident(
    db: Session,
    *,
    fingerprint: str,
    alert_name: str,
    service: str,
    severity: str,
    summary: str,
    source: str,
    simulated: bool,
    started_at: datetime,
    labels: dict[str, Any],
) -> tuple[Incident, bool]:
    """Return (incident, created). Deduplicates against active incidents by fingerprint."""
    existing = find_active_by_fingerprint(db, fingerprint)
    if existing is not None:
        return existing, False

    incident = Incident(
        fingerprint=fingerprint,
        alert_name=alert_name,
        service=service,
        severity=severity,
        status=IncidentStatus.OPEN,
        summary=summary,
        source=source,
        simulated=simulated,
        started_at=_aware(started_at),
        labels=labels,
    )
    db.add(incident)
    db.flush()
    return incident, True


def add_event(
    db: Session,
    incident: Incident,
    kind: str,
    message: str,
    data: dict[str, Any] | None = None,
    ts: datetime | None = None,
) -> IncidentEvent:
    event = IncidentEvent(
        incident_id=incident.id,
        ts=_aware(ts) if ts else datetime.now(tz=UTC),
        kind=kind,
        message=message,
        data=data or {},
    )
    db.add(event)
    db.flush()
    return event


def list_incidents(
    db: Session,
    *,
    status: str | None = None,
    service: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[Incident], int]:
    filters = []
    if status:
        filters.append(Incident.status == status)
    if service:
        filters.append(Incident.service == service)

    count_stmt = select(func.count(Incident.id)).where(*filters)
    total = int(db.scalar(count_stmt) or 0)

    stmt = (
        select(Incident)
        .options(selectinload(Incident.ticket))
        .where(*filters)
        .order_by(Incident.id.desc())
        .limit(limit)
        .offset(offset)
    )
    items = list(db.scalars(stmt).all())
    return items, total


def get_incident_detail(db: Session, incident_id: int) -> Incident | None:
    stmt = (
        select(Incident)
        .options(
            selectinload(Incident.events),
            selectinload(Incident.actions),
            selectinload(Incident.ticket),
        )
        .where(Incident.id == incident_id)
    )
    return db.scalars(stmt).first()


def count_active_incidents(db: Session) -> int:
    stmt = select(func.count(Incident.id)).where(
        Incident.status.in_([s.value for s in ACTIVE_STATUSES])
    )
    return int(db.scalar(stmt) or 0)


def compute_stats(db: Session, simulated: bool) -> dict[str, Any]:
    total = int(db.scalar(select(func.count(Incident.id))) or 0)
    by_status_rows = db.execute(
        select(Incident.status, func.count(Incident.id)).group_by(Incident.status)
    ).all()
    counts: dict[str, int] = {str(status): int(cnt) for status, cnt in by_status_rows}

    open_count = sum(counts.get(s.value, 0) for s in ACTIVE_STATUSES)
    recovered = counts.get(IncidentStatus.RECOVERED, 0)
    escalated = counts.get(IncidentStatus.ESCALATED, 0)
    resolved = counts.get(IncidentStatus.RESOLVED, 0)
    observed = counts.get(IncidentStatus.OBSERVED, 0)
    tickets_created = int(db.scalar(select(func.count(Ticket.id))) or 0)

    attempted_total = recovered + escalated
    success_rate = round((recovered / attempted_total) * 100, 1) if attempted_total > 0 else None

    rec_rows = list(
        db.scalars(
            select(Incident)
            .where(Incident.recovery_seconds.is_not(None))
            .order_by(Incident.id.desc())
            .limit(20)
        ).all()
    )
    mttr = (
        round(
            sum(r.recovery_seconds for r in rec_rows if r.recovery_seconds is not None)
            / len(rec_rows),
            2,
        )
        if rec_rows
        else None
    )
    recent_recoveries = [
        {
            "incident_id": r.id,
            "service": r.service,
            "alert_name": r.alert_name,
            "recovery_seconds": round(r.recovery_seconds, 2)
            if r.recovery_seconds is not None
            else 0.0,
            "resolved_at": r.resolved_at.isoformat() if r.resolved_at else None,
            "simulated": r.simulated,
        }
        for r in reversed(rec_rows)
    ]

    return {
        "total_incidents": total,
        "open_incidents": open_count,
        "recovered_incidents": recovered,
        "escalated_incidents": escalated,
        "resolved_incidents": resolved,
        "observed_incidents": observed,
        "tickets_created": tickets_created,
        "success_rate": success_rate,
        "mttr_seconds": mttr,
        "recent_recoveries": recent_recoveries,
        "simulated": simulated,
    }
