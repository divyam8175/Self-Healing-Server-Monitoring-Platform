"""Core remediation engine executing safe recovery actions with verification."""

from __future__ import annotations

import hashlib
import logging
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime

from sqlalchemy.orm import Session, sessionmaker

from app.core.config import Settings
from app.models.incident import IncidentSource, IncidentStatus, RecoveryAction
from app.providers.base import RemediationProvider
from app.schemas.api import AlertIn, AlertmanagerPayload
from app.services.cooldown import CooldownGuard
from app.services.incident_service import (
    add_event,
    count_active_incidents,
    find_active_by_fingerprint,
    find_latest_by_fingerprint,
    get_or_create_incident,
)
from app.services.metrics import OPEN_INCIDENTS, RECOVERIES_TOTAL, RECOVERY_DURATION_SECONDS
from app.services.rules import lookup_rule
from app.services.ticket_service import TicketService

logger = logging.getLogger(__name__)


def _default_clock() -> datetime:
    return datetime.now(tz=UTC)


def _derive_fingerprint(alert: AlertIn, alert_name: str, service: str) -> str:
    if alert.fingerprint and alert.fingerprint.strip():
        return alert.fingerprint.strip()[:128]
    raw = f"{alert_name}|{service}|{alert.labels.get('instance', '')}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:32]


def _ensure_utc(dt: datetime | None, fallback: datetime) -> datetime:
    if dt is None:
        return fallback
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


class RemediationEngine:
    """Processes alerts, runs allowlisted recovery actions, verifies health, and escalates."""

    def __init__(
        self,
        session_factory: sessionmaker[Session],
        provider: RemediationProvider,
        ticket_service: TicketService,
        settings: Settings,
        clock: Callable[[], datetime] = _default_clock,
        sleep_fn: Callable[[float], None] = time.sleep,
    ) -> None:
        self._session_factory = session_factory
        self._provider = provider
        self._tickets = ticket_service
        self._settings = settings
        self._clock = clock
        self._sleep = sleep_fn
        self._locks_guard = threading.Lock()
        self._service_locks: dict[str, threading.Lock] = {}

    def _service_lock(self, service: str) -> threading.Lock:
        with self._locks_guard:
            lock = self._service_locks.get(service)
            if lock is None:
                lock = threading.Lock()
                self._service_locks[service] = lock
            return lock

    def _update_open_gauge(self, db: Session) -> None:
        try:
            OPEN_INCIDENTS.set(count_active_incidents(db))
        except Exception as exc:
            logger.debug("Failed to update open incidents gauge: %s", exc)

    def handle_alertmanager_payload(self, payload: AlertmanagerPayload) -> None:
        for alert in payload.alerts:
            try:
                self.handle_alert(alert, source=IncidentSource.ALERTMANAGER)
            except Exception:
                logger.exception("Failed processing Alertmanager alert")

    def handle_alert(
        self,
        alert: AlertIn,
        *,
        source: str = IncidentSource.ALERTMANAGER,
        override_action: str | None = None,
    ) -> int | None:
        """Process a single firing or resolved alert and return its incident ID."""
        alert_name = alert.labels.get("alertname", "UnknownAlert")[:128]
        service = alert.labels.get("service", "host")[:128]
        severity = alert.labels.get("severity", "warning")[:32]
        summary = (
            alert.annotations.get("summary")
            or alert.annotations.get("description")
            or f"{alert_name} on {service}"
        )[:512]
        fingerprint = _derive_fingerprint(alert, alert_name, service)

        with self._service_lock(service):
            if alert.status == "resolved":
                return self._handle_resolved(fingerprint, alert_name, service)
            return self._handle_firing(
                alert=alert,
                fingerprint=fingerprint,
                alert_name=alert_name,
                service=service,
                severity=severity,
                summary=summary,
                source=source,
                override_action=override_action,
            )

    def _handle_resolved(self, fingerprint: str, alert_name: str, service: str) -> int | None:
        with self._session_factory() as db:
            incident = find_active_by_fingerprint(db, fingerprint) or find_latest_by_fingerprint(
                db, fingerprint
            )
            if incident is None:
                logger.info("Resolved alert %s/%s had no matching incident", alert_name, service)
                return None
            now = self._clock()
            add_event(
                db,
                incident,
                "alert_resolved",
                f"Alert '{alert_name}' resolved for '{service}'.",
                ts=now,
            )
            if incident.status in (
                IncidentStatus.OPEN,
                IncidentStatus.OBSERVED,
                IncidentStatus.ESCALATED,
                IncidentStatus.REMEDIATING,
            ):
                incident.status = IncidentStatus.RESOLVED
                incident.resolved_at = now
            db.commit()
            self._update_open_gauge(db)
            return incident.id

    def _handle_firing(
        self,
        *,
        alert: AlertIn,
        fingerprint: str,
        alert_name: str,
        service: str,
        severity: str,
        summary: str,
        source: str,
        override_action: str | None,
    ) -> int:
        now = self._clock()
        alert_started = _ensure_utc(alert.startsAt, now)
        started_at = alert_started if alert_started <= now else now
        simulated = self._provider.simulated or source == IncidentSource.SIMULATION

        with self._session_factory() as db:
            incident, created = get_or_create_incident(
                db,
                fingerprint=fingerprint,
                alert_name=alert_name,
                service=service,
                severity=severity,
                summary=summary,
                source=source,
                simulated=simulated,
                started_at=started_at,
                labels=dict(alert.labels),
            )
            add_event(
                db,
                incident,
                "alert_received",
                f"Firing alert '{alert_name}' for '{service}' (source={source}).",
                data={"created": created, "severity": severity},
                ts=now,
            )

            rule = lookup_rule(alert_name)
            action = override_action or rule.action

            # Observe-only rule (host alerts or unknown alerts)
            if action is None:
                incident.status = IncidentStatus.OBSERVED
                add_event(db, incident, "note", rule.description, ts=now)
                db.commit()
                self._update_open_gauge(db)
                return incident.id

            # Already escalated -> do not loop or create duplicate tickets
            if incident.status == IncidentStatus.ESCALATED:
                add_event(
                    db,
                    incident,
                    "note",
                    "Incident is already escalated; skipping remediation and ticket creation.",
                    ts=now,
                )
                db.commit()
                self._update_open_gauge(db)
                return incident.id

            # Only check healthy-on-arrival for restart actions (disk volume alerts need rotation)
            if action == "restart":
                initial_health = self._provider.check_health(service)
                if initial_health.healthy:
                    latest = find_latest_by_fingerprint(db, fingerprint)
                    within_grace = False
                    if (
                        latest is not None
                        and latest.status == IncidentStatus.RECOVERED
                        and latest.resolved_at is not None
                    ):
                        resolved_utc = _ensure_utc(latest.resolved_at, now)
                        if (now - resolved_utc).total_seconds() <= (
                            self._settings.RECENT_RECOVERY_GRACE_SECONDS
                        ):
                            within_grace = True
                    if within_grace:
                        add_event(
                            db,
                            incident,
                            "note",
                            "Duplicate alert received after recent recovery; service is healthy.",
                            ts=now,
                        )
                        incident.status = IncidentStatus.RECOVERED
                        incident.resolved_at = now
                    else:
                        add_event(
                            db,
                            incident,
                            "health_check",
                            f"Service already healthy on arrival ({initial_health.detail}).",
                            ts=now,
                        )
                        incident.status = IncidentStatus.RESOLVED
                        incident.resolved_at = now
                    db.commit()
                    self._update_open_gauge(db)
                    return incident.id

            # Cooldown and loop guard check
            guard = CooldownGuard(db, self._settings)
            decision = guard.check(service=service, action=action, now=now)
            if not decision.allowed:
                event_kind = "loop_guard" if decision.reason == "loop_guard" else "cooldown_skip"
                add_event(db, incident, event_kind, decision.detail, ts=now)
                if decision.reason == "loop_guard":
                    incident.status = IncidentStatus.ESCALATED
                    add_event(
                        db,
                        incident,
                        "escalated",
                        "Escalating incident due to restart-loop guard.",
                        ts=now,
                    )
                    db.commit()
                    RECOVERIES_TOTAL.labels(result="escalated").inc()
                    self._tickets.ensure_ticket(db, incident)
                else:
                    db.commit()
                self._update_open_gauge(db)
                return incident.id

            # Remediation attempts with health verification
            incident.status = IncidentStatus.REMEDIATING
            db.commit()
            self._update_open_gauge(db)

            recovered = False
            for attempt_no in range(1, self._settings.MAX_RECOVERY_ATTEMPTS + 1):
                attempt_start = self._clock()
                incident.attempts = attempt_no
                action_row = RecoveryAction(
                    incident_id=incident.id,
                    service=service,
                    action=action,
                    attempt_no=attempt_no,
                    started_at=attempt_start,
                    simulated=self._provider.simulated,
                )
                db.add(action_row)
                add_event(
                    db,
                    incident,
                    "action_started",
                    f"Starting '{action}' on '{service}' (attempt {attempt_no}/"
                    f"{self._settings.MAX_RECOVERY_ATTEMPTS}).",
                    data={
                        "action": action,
                        "attempt": attempt_no,
                        "simulated": self._provider.simulated,
                    },
                    ts=attempt_start,
                )
                db.commit()

                if action == "restart":
                    result = self._provider.restart_service(service)
                else:
                    result = self._provider.rotate_logs(service)

                action_row.success = result.success
                action_row.error = result.error
                if result.success:
                    add_event(
                        db,
                        incident,
                        "action_succeeded",
                        result.message,
                        data={"action": action, "attempt": attempt_no},
                        ts=self._clock(),
                    )
                else:
                    add_event(
                        db,
                        incident,
                        "action_failed",
                        f"{result.message} ({result.error or 'unknown error'})",
                        data={"action": action, "attempt": attempt_no},
                        ts=self._clock(),
                    )

                verified = False
                last_detail = "verification skipped"
                if result.success:
                    if action == "rotate_logs":
                        verified = True
                        last_detail = "demo volume rotated"
                    else:
                        for retry in range(self._settings.HEALTHCHECK_RETRIES):
                            if retry > 0 and self._settings.HEALTHCHECK_INTERVAL_SECONDS > 0:
                                self._sleep(self._settings.HEALTHCHECK_INTERVAL_SECONDS)
                            health = self._provider.check_health(service)
                            last_detail = health.detail
                            if health.healthy:
                                verified = True
                                break

                finish_time = self._clock()
                action_row.verified = verified
                action_row.finished_at = finish_time

                if verified:
                    add_event(
                        db,
                        incident,
                        "verification_passed",
                        f"Verification succeeded for '{service}' ({last_detail}).",
                        ts=finish_time,
                    )
                    incident.status = IncidentStatus.RECOVERED
                    incident.resolved_at = finish_time
                    inc_start = _ensure_utc(incident.started_at, finish_time)
                    rec_secs = max(0.0, round((finish_time - inc_start).total_seconds(), 2))
                    incident.recovery_seconds = rec_secs
                    db.commit()
                    RECOVERIES_TOTAL.labels(result="recovered").inc()
                    RECOVERY_DURATION_SECONDS.observe(rec_secs)
                    recovered = True
                    break

                add_event(
                    db,
                    incident,
                    "verification_failed",
                    f"Verification failed after attempt {attempt_no} ({last_detail}).",
                    ts=finish_time,
                )
                db.commit()

            if not recovered:
                esc_time = self._clock()
                incident.status = IncidentStatus.ESCALATED
                add_event(
                    db,
                    incident,
                    "escalated",
                    f"All {self._settings.MAX_RECOVERY_ATTEMPTS} remediation attempts failed; "
                    "creating ticket.",
                    ts=esc_time,
                )
                db.commit()
                RECOVERIES_TOTAL.labels(result="escalated").inc()
                self._tickets.ensure_ticket(db, incident)

            self._update_open_gauge(db)
            return incident.id
