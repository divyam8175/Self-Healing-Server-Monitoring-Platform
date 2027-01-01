"""Base interface and context object for root-cause summary generators."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class RootCauseContext:
    incident_id: int
    alert_name: str
    service: str
    severity: str
    simulated: bool
    actions_taken: list[str]
    timeline_notes: list[str]
    redacted_logs: str

    def to_prompt(self) -> str:
        actions = "\n".join(f"- {a}" for a in self.actions_taken) or "- none"
        notes = "\n".join(f"- {n}" for n in self.timeline_notes[-10:]) or "- none"
        logs = self.redacted_logs[-4000:] if self.redacted_logs else "(no logs captured)"
        mode = "SIMULATED DEMO" if self.simulated else "LIVE DOCKER"
        return (
            "You are an SRE assistant writing a concise root-cause summary for an incident ticket. "
            "Respond in 3-5 short bullet points: probable cause, evidence, "
            "actions already attempted, "
            "and recommended next step.\n\n"
            f"Mode: {mode}\n"
            f"Incident ID: {self.incident_id}\n"
            f"Alert: {self.alert_name}\n"
            f"Service: {self.service}\n"
            f"Severity: {self.severity}\n"
            f"Actions taken:\n{actions}\n"
            f"Timeline:\n{notes}\n"
            f"Recent redacted logs:\n{logs}\n"
        )


class LLMProvider(ABC):
    """Abstract root-cause summarizer."""

    name: str

    @abstractmethod
    def summarize(self, context: RootCauseContext) -> str:
        """Generate a plain-text root-cause summary from redacted incident context."""
