"""LLM fallback chain: Ollama -> hosted OpenAI-compatible API -> template."""

from __future__ import annotations

import logging

from app.core.config import Settings
from app.services.llm.base import LLMProvider, RootCauseContext
from app.services.llm.hosted import HostedLLMProvider
from app.services.llm.ollama import OllamaProvider
from app.services.llm.template import TemplateLLMProvider

logger = logging.getLogger(__name__)


class LLMChain:
    """Runs configured LLM providers in order and guarantees a deterministic fallback."""

    def __init__(self, settings: Settings, providers: list[LLMProvider] | None = None) -> None:
        self._template = TemplateLLMProvider()
        if providers is not None:
            self._providers = providers
        else:
            self._providers = self._build_providers(settings)

    def _build_providers(self, settings: Settings) -> list[LLMProvider]:
        mode = settings.LLM_PROVIDER
        chain: list[LLMProvider] = []
        if mode == "template":
            return [self._template]
        if mode in ("auto", "ollama") and settings.OLLAMA_URL.strip():
            chain.append(
                OllamaProvider(
                    base_url=settings.OLLAMA_URL.strip(),
                    model=settings.OLLAMA_MODEL.strip() or "llama3.2:1b",
                    timeout_seconds=settings.LLM_TIMEOUT_SECONDS,
                )
            )
        if (
            mode in ("auto", "hosted")
            and settings.LLM_API_KEY.strip()
            and settings.LLM_API_BASE_URL.strip()
        ):
            chain.append(
                HostedLLMProvider(
                    api_base_url=settings.LLM_API_BASE_URL.strip(),
                    api_key=settings.LLM_API_KEY.strip(),
                    model=settings.LLM_MODEL.strip() or "llama-3.1-8b-instant",
                    timeout_seconds=settings.LLM_TIMEOUT_SECONDS,
                )
            )
        chain.append(self._template)
        return chain

    def summarize(self, context: RootCauseContext) -> tuple[str, str]:
        """Return (summary_text, provider_name)."""
        for provider in self._providers:
            try:
                text = provider.summarize(context)
                if text.strip():
                    return text.strip(), provider.name
            except Exception as exc:
                logger.warning("LLM provider '%s' failed; falling back: %s", provider.name, exc)
        return self._template.summarize(context), self._template.name
