"""Persisted cooldown and restart-loop protection."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.incident import RecoveryAction


@dataclass(frozen=True)
class GuardDecision:
    allowed: bool
    reason: str  # "ok" | "cooldown" | "loop_guard"
    detail: str


class CooldownGuard:
    """Enforces per-service cooldown and max-actions-per-window using DB rows."""

    def __init__(self, db: Session, settings: Settings) -> None:
        self._db = db
        self._settings = settings

    def check(self, service: str, action: str, now: datetime | None = None) -> GuardDecision:
        current = now or datetime.now(tz=UTC)
        if current.tzinfo is None:
            current = current.replace(tzinfo=UTC)

        window_start = current - timedelta(seconds=self._settings.ACTION_WINDOW_SECONDS)
        stmt = (
            select(RecoveryAction)
            .where(
                RecoveryAction.service == service,
                RecoveryAction.action == action,
                RecoveryAction.started_at >= window_start,
            )
            .order_by(RecoveryAction.started_at.desc())
        )
        recent = list(self._db.scalars(stmt).all())

        if len(recent) >= self._settings.MAX_ACTIONS_PER_WINDOW:
            return GuardDecision(
                allowed=False,
                reason="loop_guard",
                detail=(
                    f"Loop guard triggered: {len(recent)} '{action}' actions in last "
                    f"{self._settings.ACTION_WINDOW_SECONDS}s "
                    f"(limit {self._settings.MAX_ACTIONS_PER_WINDOW})."
                ),
            )

        if recent:
            last_started = recent[0].started_at
            if last_started.tzinfo is None:
                last_started = last_started.replace(tzinfo=UTC)
            elapsed = (current - last_started).total_seconds()
            if elapsed < self._settings.RECOVERY_COOLDOWN_SECONDS:
                remaining = round(self._settings.RECOVERY_COOLDOWN_SECONDS - elapsed, 1)
                return GuardDecision(
                    allowed=False,
                    reason="cooldown",
                    detail=(
                        f"Cooldown active for '{service}' ({action}): "
                        f"{remaining}s remaining of {self._settings.RECOVERY_COOLDOWN_SECONDS}s."
                    ),
                )

        return GuardDecision(allowed=True, reason="ok", detail="Action allowed.")
