"""JIRA REST API v3 client with retry/backoff and automatic mock mode."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any

import httpx

from app.core.config import Settings

logger = logging.getLogger(__name__)

MAX_DESCRIPTION_CHARS = 20_000


@dataclass(frozen=True)
class JiraTicketResult:
    key: str
    url: str | None
    mock: bool


class JiraClient:
    """Creates JIRA issues via REST API v3, or returns mock tickets when unconfigured."""

    def __init__(
        self,
        settings: Settings,
        http_client: httpx.Client | None = None,
        sleep_fn: Any = time.sleep,
    ) -> None:
        self._settings = settings
        self._http = http_client
        self._sleep = sleep_fn

    @property
    def is_mock(self) -> bool:
        return not self._settings.jira_configured

    def create_issue(
        self,
        *,
        incident_id: int,
        summary_title: str,
        root_cause_summary: str,
        service: str,
        alert_name: str,
        actions_taken: list[str],
        redacted_logs: str,
        simulated: bool,
    ) -> JiraTicketResult:
        if self.is_mock:
            key = f"MOCK-{incident_id}"
            logger.info(
                "JIRA credentials not configured; created mock ticket %s for incident %s",
                key,
                incident_id,
            )
            return JiraTicketResult(key=key, url=None, mock=True)

        base_url = self._settings.JIRA_BASE_URL.rstrip("/")
        url = f"{base_url}/rest/api/3/issue"
        mode_tag = "SIMULATED" if simulated else "LIVE"
        actions_block = "\n".join(f"- {a}" for a in actions_taken) or "- None"
        logs_trimmed = redacted_logs[-MAX_DESCRIPTION_CHARS:] if redacted_logs else "(none)"

        body_text = (
            f"Mode: {mode_tag}\n"
            f"Incident ID: {incident_id}\n"
            f"Service: {service}\n"
            f"Alert: {alert_name}\n\n"
            f"Root Cause Summary:\n{root_cause_summary}\n\n"
            f"Actions Taken:\n{actions_block}\n\n"
            f"Recent Redacted Logs:\n{logs_trimmed}"
        )[:MAX_DESCRIPTION_CHARS]

        payload: dict[str, Any] = {
            "fields": {
                "project": {"key": self._settings.JIRA_PROJECT_KEY},
                "summary": summary_title[:250],
                "issuetype": {"name": self._settings.JIRA_ISSUE_TYPE},
                "labels": ["selfheal", f"selfheal-incident-{incident_id}"],
                "description": {
                    "type": "doc",
                    "version": 1,
                    "content": [
                        {
                            "type": "paragraph",
                            "content": [{"type": "text", "text": body_text}],
                        }
                    ],
                },
            }
        }

        auth = (self._settings.JIRA_EMAIL, self._settings.JIRA_API_TOKEN)
        last_exc: Exception | None = None
        client = self._http or httpx.Client(timeout=httpx.Timeout(10.0))
        owns_client = self._http is None
        try:
            for attempt in range(3):
                try:
                    resp = client.post(url, json=payload, auth=auth)
                    if resp.status_code in (429, 500, 502, 503, 504):
                        last_exc = httpx.HTTPStatusError(
                            f"Transient JIRA error {resp.status_code}",
                            request=resp.request,
                            response=resp,
                        )
                        if attempt < 2:
                            self._sleep(2**attempt)
                            continue
                        resp.raise_for_status()
                    resp.raise_for_status()
                    data = resp.json()
                    key = str(data["key"])
                    issue_url = f"{base_url}/browse/{key}"
                    return JiraTicketResult(key=key, url=issue_url, mock=False)
                except httpx.TransportError as exc:
                    last_exc = exc
                    if attempt < 2:
                        self._sleep(2**attempt)
                        continue
                    raise
        finally:
            if owns_client:
                client.close()

        if last_exc is not None:
            raise last_exc
        raise RuntimeError("JIRA issue creation failed unexpectedly.")
