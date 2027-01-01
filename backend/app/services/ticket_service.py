"""Deduplicated ticket creation with secret redaction and LLM root-cause summaries."""

from __future__ import annotations

import logging
import threading

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.redact import redact_secrets
from app.models.incident import Incident, IncidentEvent, RecoveryAction, Ticket
from app.providers.base import RemediationProvider
from app.services.incident_service import add_event
from app.services.jira_client import JiraClient
from app.services.llm.base import RootCauseContext
from app.services.llm.chain import LLMChain

logger = logging.getLogger(__name__)


class TicketService:
    """Ensures at most one JIRA (or mock) ticket per incident even under concurrency."""

    def __init__(
        self,
        settings: Settings,
        provider: RemediationProvider,
        jira_client: JiraClient | None = None,
        llm_chain: LLMChain | None = None,
    ) -> None:
        self._settings = settings
        self._provider = provider
        self._jira = jira_client or JiraClient(settings)
        self._llm = llm_chain or LLMChain(settings)
        self._locks_guard = threading.Lock()
        self._incident_locks: dict[int, threading.Lock] = {}

    def _lock_for(self, incident_id: int) -> threading.Lock:
        with self._locks_guard:
            lock = self._incident_locks.get(incident_id)
            if lock is None:
                lock = threading.Lock()
                self._incident_locks[incident_id] = lock
            return lock

    def ensure_ticket(self, db: Session, incident: Incident) -> Ticket:
        """Return existing ticket for incident or create exactly one new ticket."""
        with self._lock_for(incident.id):
            existing = db.scalars(select(Ticket).where(Ticket.incident_id == incident.id)).first()
            if existing is not None:
                return existing

            try:
                raw_logs = self._provider.get_logs(incident.service, lines=100)
            except Exception as exc:
                raw_logs = f"[logs unavailable: {exc}]"

            redacted_logs = redact_secrets(raw_logs, self._settings.secret_values)
            actions = list(
                db.scalars(
                    select(RecoveryAction)
                    .where(RecoveryAction.incident_id == incident.id)
                    .order_by(RecoveryAction.id)
                ).all()
            )
            events = list(
                db.scalars(
                    select(IncidentEvent)
                    .where(IncidentEvent.incident_id == incident.id)
                    .order_by(IncidentEvent.id)
                ).all()
            )

            actions_taken = [
                redact_secrets(
                    f"Attempt #{a.attempt_no}: {a.action} "
                    f"(success={a.success}, verified={a.verified}"
                    + (f", error={a.error}" if a.error else "")
                    + ")",
                    self._settings.secret_values,
                )
                for a in actions
            ]
            timeline_notes = [
                redact_secrets(f"{e.kind}: {e.message}", self._settings.secret_values)
                for e in events
            ]

            context = RootCauseContext(
                incident_id=incident.id,
                alert_name=incident.alert_name,
                service=incident.service,
                severity=incident.severity,
                simulated=incident.simulated,
                actions_taken=actions_taken,
                timeline_notes=timeline_notes,
                redacted_logs=redacted_logs,
            )

            summary_text, provider_name = self._llm.summarize(context)
            safe_summary = redact_secrets(summary_text, self._settings.secret_values)
            mode_prefix = "[DEMO] " if incident.simulated else ""
            title = (
                f"{mode_prefix}[Self-Heal] {incident.alert_name} "
                f"on {incident.service} (#{incident.id})"
            )

            jira_result = self._jira.create_issue(
                incident_id=incident.id,
                summary_title=title,
                root_cause_summary=safe_summary,
                service=incident.service,
                alert_name=incident.alert_name,
                actions_taken=actions_taken,
                redacted_logs=redacted_logs,
                simulated=incident.simulated,
            )

            ticket = Ticket(
                incident_id=incident.id,
                key=jira_result.key,
                url=jira_result.url,
                mock=jira_result.mock,
                summary_provider=provider_name,
                summary=safe_summary,
            )
            db.add(ticket)
            try:
                db.flush()
            except IntegrityError:
                db.rollback()
                winner = db.scalars(select(Ticket).where(Ticket.incident_id == incident.id)).first()
                if winner is not None:
                    return winner
                raise

            label = "mock ticket" if ticket.mock else "JIRA ticket"
            add_event(
                db,
                incident,
                "ticket_created",
                f"Created {label} {ticket.key} (summary via {ticket.summary_provider}).",
                data={"ticket_key": ticket.key, "mock": ticket.mock, "provider": provider_name},
            )
            db.commit()
            db.refresh(ticket)
            return ticket
