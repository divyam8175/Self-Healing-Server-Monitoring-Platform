"""Hosted OpenAI-compatible LLM provider (e.g. Groq or Gemini OpenAI endpoint)."""

from __future__ import annotations

import httpx

from app.services.llm.base import LLMProvider, RootCauseContext


class HostedLLMProvider(LLMProvider):
    name = "hosted"

    def __init__(
        self,
        api_base_url: str,
        api_key: str,
        model: str,
        timeout_seconds: float = 20.0,
    ) -> None:
        self._url = f"{api_base_url.rstrip('/')}/chat/completions"
        self._api_key = api_key
        self._model = model
        self._timeout = timeout_seconds

    def summarize(self, context: RootCauseContext) -> str:
        headers = {"Authorization": f"Bearer {self._api_key}"}
        payload = {
            "model": self._model,
            "messages": [
                {
                    "role": "system",
                    "content": "You are a concise SRE assistant writing root-cause summaries.",
                },
                {"role": "user", "content": context.to_prompt()},
            ],
            "temperature": 0.2,
            "max_tokens": 350,
        }
        with httpx.Client(timeout=httpx.Timeout(self._timeout)) as client:
            resp = client.post(self._url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
        choices = data.get("choices", [])
        if not choices:
            raise ValueError("Hosted LLM returned no choices.")
        content = str(choices[0].get("message", {}).get("content", "")).strip()
        if not content:
            raise ValueError("Hosted LLM returned empty content.")
        return content
