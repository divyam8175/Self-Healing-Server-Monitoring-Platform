"""Tests for ticket deduplication including concurrent callers."""

from __future__ import annotations

import threading

from app.models.incident import Incident, Ticket
from app.services.ticket_service import TicketService
from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker


def test_ensure_ticket_idempotent(
    session_factory: sessionmaker[Session], ticket_service: TicketService
) -> None:
    with session_factory() as db:
        inc = Incident(
            fingerprint="fp-dedup",
            alert_name="DemoServiceDown",
            service="web-api",
            simulated=True,
        )
        db.add(inc)
        db.commit()
        db.refresh(inc)

        t1 = ticket_service.ensure_ticket(db, inc)
        t2 = ticket_service.ensure_ticket(db, inc)
        assert t1.id == t2.id
        assert t1.key == f"MOCK-{inc.id}"
        assert t1.mock is True

        count = db.scalar(select(func.count(Ticket.id)))
        assert count == 1


def test_ensure_ticket_concurrent_creates_exactly_one(
    session_factory: sessionmaker[Session], ticket_service: TicketService
) -> None:
    with session_factory() as db:
        inc = Incident(
            fingerprint="fp-race",
            alert_name="DemoServiceDown",
            service="web-api",
            simulated=True,
        )
        db.add(inc)
        db.commit()
        inc_id = inc.id

    keys: list[str] = []
    errors: list[Exception] = []
    lock = threading.Lock()

    def worker() -> None:
        try:
            with session_factory() as thread_db:
                row = thread_db.get(Incident, inc_id)
                assert row is not None
                ticket = ticket_service.ensure_ticket(thread_db, row)
                with lock:
                    keys.append(ticket.key)
        except Exception as exc:
            with lock:
                errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert not errors
    assert len(set(keys)) == 1
    with session_factory() as db:
        assert db.scalar(select(func.count(Ticket.id))) == 1
