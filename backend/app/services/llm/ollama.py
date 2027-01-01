"""Ollama local LLM provider."""

from __future__ import annotations

import httpx

from app.services.llm.base import LLMProvider, RootCauseContext


class OllamaProvider(LLMProvider):
    name = "ollama"

    def __init__(self, base_url: str, model: str, timeout_seconds: float = 20.0) -> None:
        self._url = f"{base_url.rstrip('/')}/api/generate"
        self._model = model
        self._timeout = timeout_seconds

    def summarize(self, context: RootCauseContext) -> str:
        payload = {
            "model": self._model,
            "prompt": context.to_prompt(),
            "stream": False,
        }
        with httpx.Client(timeout=httpx.Timeout(self._timeout)) as client:
            resp = client.post(self._url, json=payload)
            resp.raise_for_status()
            data = resp.json()
        text = str(data.get("response", "")).strip()
        if not text:
            raise ValueError("Ollama returned an empty response.")
        return text
