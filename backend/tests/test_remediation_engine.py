"""Tests for RemediationEngine end-to-end recovery, escalation, cooldown, and deduplication."""

from __future__ import annotations

from app.models.incident import IncidentStatus, Ticket
from app.providers.simulation_provider import SimulationProvider
from app.schemas.api import AlertIn
from app.services.incident_service import get_incident_detail
from app.services.remediation_engine import RemediationEngine
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker
from tests.conftest import FakeClock


def test_engine_recovers_crashed_service(
    engine: RemediationEngine,
    sim_provider: SimulationProvider,
    session_factory: sessionmaker[Session],
    fake_clock: FakeClock,
) -> None:
    sim_provider.break_service("web-api")
    alert = AlertIn(
        status="firing",
        labels={"alertname": "DemoServiceDown", "service": "web-api", "severity": "critical"},
        startsAt=fake_clock.now,
        fingerprint="fp-rec-1",
    )
    fake_clock.advance(5)
    inc_id = engine.handle_alert(alert)
    assert inc_id is not None

    with session_factory() as db:
        inc = get_incident_detail(db, inc_id)
        assert inc is not None
        assert inc.status == IncidentStatus.RECOVERED
        assert inc.recovery_seconds == 5.0
        assert inc.attempts == 1
        assert inc.ticket is None
        assert sim_provider.check_health("web-api").healthy is True


def test_engine_escalates_and_creates_single_ticket(
    engine: RemediationEngine,
    sim_provider: SimulationProvider,
    session_factory: sessionmaker[Session],
    fake_clock: FakeClock,
) -> None:
    sim_provider.break_permanently("payment-worker")
    alert = AlertIn(
        status="firing",
        labels={
            "alertname": "DemoServiceDown",
            "service": "payment-worker",
            "severity": "critical",
        },
        startsAt=fake_clock.now,
        fingerprint="fp-perm-1",
    )
    inc_id = engine.handle_alert(alert)
    assert inc_id is not None

    # Repeat alert while already escalated must NOT create a second ticket
    fake_clock.advance(45)
    inc_id_repeat = engine.handle_alert(alert)
    assert inc_id_repeat == inc_id

    with session_factory() as db:
        inc = get_incident_detail(db, inc_id)
        assert inc is not None
        assert inc.status == IncidentStatus.ESCALATED
        assert inc.attempts == 2
        assert inc.ticket is not None
        assert inc.ticket.mock is True
        assert db.scalar(select(func.count(Ticket.id))) == 1


def test_engine_observes_host_alerts_without_actions(
    engine: RemediationEngine,
    session_factory: sessionmaker[Session],
) -> None:
    alert = AlertIn(
        status="firing",
        labels={"alertname": "HostHighCPU", "service": "host", "severity": "warning"},
        fingerprint="fp-host-cpu",
    )
    inc_id = engine.handle_alert(alert)
    assert inc_id is not None
    with session_factory() as db:
        inc = get_incident_detail(db, inc_id)
        assert inc is not None
        assert inc.status == IncidentStatus.OBSERVED
        assert len(inc.actions) == 0


def test_engine_handles_healthy_on_arrival_and_resolved_alert(
    engine: RemediationEngine,
    session_factory: sessionmaker[Session],
) -> None:
    alert = AlertIn(
        status="firing",
        labels={"alertname": "DemoServiceDown", "service": "web-api", "severity": "critical"},
        fingerprint="fp-healthy",
    )
    inc_id = engine.handle_alert(alert)
    assert inc_id is not None
    with session_factory() as db:
        inc = get_incident_detail(db, inc_id)
        assert inc is not None
        assert inc.status == IncidentStatus.RESOLVED
        assert len(inc.actions) == 0

    resolved_alert = AlertIn(
        status="resolved",
        labels={"alertname": "DemoServiceDown", "service": "web-api", "severity": "critical"},
        fingerprint="fp-healthy",
    )
    assert engine.handle_alert(resolved_alert) == inc_id


def test_resolved_alert_closes_escalated_incident_and_allows_new_recovery(
    engine: RemediationEngine,
    sim_provider: SimulationProvider,
    session_factory: sessionmaker[Session],
    fake_clock: FakeClock,
) -> None:
    sim_provider.break_permanently("payment-worker")
    firing = AlertIn(
        status="firing",
        labels={
            "alertname": "DemoServiceDown",
            "service": "payment-worker",
            "severity": "critical",
        },
        startsAt=fake_clock.now,
        fingerprint="fp-esc-resolve",
    )
    first_id = engine.handle_alert(firing)
    assert first_id is not None

    with session_factory() as db:
        first_inc = get_incident_detail(db, first_id)
        assert first_inc is not None
        assert first_inc.status == IncidentStatus.ESCALATED
        assert first_inc.ticket is not None
        ticket_key = first_inc.ticket.key

    # Resolve alert should close the escalated incident while keeping the ticket row
    fake_clock.advance(60)
    resolved = AlertIn(
        status="resolved",
        labels={
            "alertname": "DemoServiceDown",
            "service": "payment-worker",
            "severity": "critical",
        },
        fingerprint="fp-esc-resolve",
    )
    assert engine.handle_alert(resolved) == first_id

    with session_factory() as db:
        closed_inc = get_incident_detail(db, first_id)
        assert closed_inc is not None
        assert closed_inc.status == IncidentStatus.RESOLVED
        assert closed_inc.resolved_at is not None
        assert closed_inc.ticket is not None
        assert closed_inc.ticket.key == ticket_key

    # A subsequent failure creates a NEW incident that recovers cleanly
    fake_clock.advance(60)
    sim_provider.reset()
    sim_provider.break_service("payment-worker")
    second_id = engine.handle_alert(firing)
    assert second_id is not None
    assert second_id != first_id

    with session_factory() as db:
        second_inc = get_incident_detail(db, second_id)
        assert second_inc is not None
        assert second_inc.status == IncidentStatus.RECOVERED
