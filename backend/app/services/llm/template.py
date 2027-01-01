"""Deterministic template fallback for root-cause summaries."""

from __future__ import annotations

from app.services.llm.base import LLMProvider, RootCauseContext


class TemplateLLMProvider(LLMProvider):
    name = "template"

    def summarize(self, context: RootCauseContext) -> str:
        mode = "SIMULATED DEMO" if context.simulated else "LIVE DOCKER"
        actions = (
            "; ".join(context.actions_taken)
            if context.actions_taken
            else "No automated recovery action succeeded"
        )
        last_lines = [line.strip() for line in context.redacted_logs.splitlines() if line.strip()][
            -3:
        ]
        evidence = " | ".join(last_lines) if last_lines else "No error log lines captured."
        return (
            f"Root Cause Summary (template fallback, {mode}):\n"
            f"- Alert: {context.alert_name} on service '{context.service}' "
            f"(severity: {context.severity}).\n"
            f"- Automated actions attempted: {actions}.\n"
            f"- Recent log evidence: {evidence}\n"
            f"- Recommended next step: Inspect '{context.service}' configuration, dependencies, "
            "and container exit reason before clearing the incident."
        )
