"""Tests for JiraClient mock mode, real REST payload, and retries."""

from __future__ import annotations

import json

import httpx
import respx
from app.core.config import Settings
from app.services.jira_client import JiraClient


def test_jira_mock_mode_when_unconfigured() -> None:
    settings = Settings(_env_file=None)  # type: ignore[call-arg]
    client = JiraClient(settings)
    assert client.is_mock is True
    res = client.create_issue(
        incident_id=42,
        summary_title="Test",
        root_cause_summary="Cause",
        service="web-api",
        alert_name="DemoServiceDown",
        actions_taken=["restart"],
        redacted_logs="log",
        simulated=True,
    )
    assert res.key == "MOCK-42"
    assert res.mock is True
    assert res.url is None


@respx.mock
def test_jira_real_mode_retries_on_503_and_sends_adf() -> None:
    settings = Settings(
        JIRA_BASE_URL="https://jira.example.com",
        JIRA_EMAIL="bot@example.com",
        JIRA_API_TOKEN="fake-jira-token",
        JIRA_PROJECT_KEY="OPS",
        _env_file=None,  # type: ignore[call-arg]
    )
    route = respx.post("https://jira.example.com/rest/api/3/issue").mock(
        side_effect=[
            httpx.Response(503),
            httpx.Response(201, json={"key": "OPS-101"}),
        ]
    )
    with httpx.Client() as http:
        client = JiraClient(settings, http_client=http, sleep_fn=lambda _s: None)
        res = client.create_issue(
            incident_id=9,
            summary_title="Service down",
            root_cause_summary="DB refused",
            service="web-api",
            alert_name="DemoServiceDown",
            actions_taken=["Attempt 1 restart"],
            redacted_logs="ERROR redacted",
            simulated=False,
        )
    assert res.key == "OPS-101"
    assert res.mock is False
    assert res.url == "https://jira.example.com/browse/OPS-101"
    assert route.call_count == 2
    sent = json.loads(route.calls[1].request.content.decode("utf-8"))
    assert sent["fields"]["project"]["key"] == "OPS"
    assert "selfheal-incident-9" in sent["fields"]["labels"]
