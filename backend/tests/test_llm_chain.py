"""Tests for LLM fallback chain: Ollama -> hosted -> template."""

from __future__ import annotations

import httpx
import respx
from app.core.config import Settings
from app.services.llm.base import RootCauseContext
from app.services.llm.chain import LLMChain


def _ctx() -> RootCauseContext:
    return RootCauseContext(
        incident_id=7,
        alert_name="DemoServiceDown",
        service="web-api",
        severity="critical",
        simulated=True,
        actions_taken=["Attempt #1: restart (success=True, verified=False)"],
        timeline_notes=["escalated: retries exhausted"],
        redacted_logs="ERROR database connection refused",
    )


@respx.mock
def test_llm_chain_falls_back_ollama_to_hosted_to_template() -> None:
    settings = Settings(
        LLM_PROVIDER="auto",
        OLLAMA_URL="http://ollama:11434",
        LLM_API_BASE_URL="https://llm.example.com/v1",
        LLM_API_KEY="fake-key-for-test",
        LLM_MODEL="test-model",
        _env_file=None,  # type: ignore[call-arg]
    )
    respx.post("http://ollama:11434/api/generate").mock(return_value=httpx.Response(500))
    respx.post("https://llm.example.com/v1/chat/completions").mock(
        return_value=httpx.Response(
            200,
            json={"choices": [{"message": {"content": "DB unreachable; check network."}}]},
        )
    )
    summary, provider = LLMChain(settings).summarize(_ctx())
    assert provider == "hosted"
    assert "DB unreachable" in summary


@respx.mock
def test_llm_chain_falls_back_to_template_when_all_fail() -> None:
    settings = Settings(
        LLM_PROVIDER="auto",
        OLLAMA_URL="http://ollama:11434",
        LLM_API_BASE_URL="https://llm.example.com/v1",
        LLM_API_KEY="fake-key-for-test",
        LLM_MODEL="test-model",
        _env_file=None,  # type: ignore[call-arg]
    )
    respx.post("http://ollama:11434/api/generate").mock(side_effect=httpx.ConnectError("down"))
    respx.post("https://llm.example.com/v1/chat/completions").mock(return_value=httpx.Response(503))

    summary, provider = LLMChain(settings).summarize(_ctx())
    assert provider == "template"
    assert "DemoServiceDown" in summary
