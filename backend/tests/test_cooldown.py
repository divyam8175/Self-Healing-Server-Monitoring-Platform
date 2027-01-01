"""Tests for cooldown and restart-loop guard."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from app.core.config import Settings
from app.models.incident import Incident, RecoveryAction
from app.services.cooldown import CooldownGuard
from sqlalchemy.orm import Session, sessionmaker


def _insert_action(
    db: Session, incident_id: int, service: str, action: str, started_at: datetime
) -> None:
    db.add(
        RecoveryAction(
            incident_id=incident_id,
            service=service,
            action=action,
            attempt_no=1,
            started_at=started_at,
            success=True,
            verified=False,
        )
    )
    db.flush()


def test_cooldown_blocks_then_allows(
    session_factory: sessionmaker[Session], test_settings: Settings
) -> None:
    base = datetime(2027, 1, 1, 12, 0, 0, tzinfo=UTC)
    with session_factory() as db:
        inc = Incident(fingerprint="fp1", alert_name="DemoServiceDown", service="web-api")
        db.add(inc)
        db.flush()
        _insert_action(db, inc.id, "web-api", "restart", base)
        db.commit()

        guard = CooldownGuard(db, test_settings)
        blocked = guard.check("web-api", "restart", now=base + timedelta(seconds=10))
        assert not blocked.allowed
        assert blocked.reason == "cooldown"

        allowed = guard.check("web-api", "restart", now=base + timedelta(seconds=31))
        assert allowed.allowed


def test_loop_guard_blocks_after_max_actions(
    session_factory: sessionmaker[Session], test_settings: Settings
) -> None:
    base = datetime(2027, 1, 1, 12, 0, 0, tzinfo=UTC)
    with session_factory() as db:
        inc = Incident(fingerprint="fp2", alert_name="DemoServiceDown", service="web-api")
        db.add(inc)
        db.flush()
        for i in range(test_settings.MAX_ACTIONS_PER_WINDOW):
            _insert_action(db, inc.id, "web-api", "restart", base + timedelta(seconds=i * 60))
        db.commit()

        guard = CooldownGuard(db, test_settings)
        decision = guard.check(
            "web-api",
            "restart",
            now=base + timedelta(seconds=test_settings.MAX_ACTIONS_PER_WINDOW * 60),
        )
        assert not decision.allowed
        assert decision.reason == "loop_guard"
