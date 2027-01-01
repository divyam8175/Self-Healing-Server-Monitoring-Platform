"""Provider factory selecting DockerProvider or SimulationProvider from settings."""

from __future__ import annotations

from app.core.config import Settings
from app.providers.base import RemediationProvider
from app.providers.docker_provider import DockerProvider
from app.providers.simulation_provider import SimulationProvider


def build_provider(settings: Settings) -> RemediationProvider:
    """Instantiate the configured remediation provider."""
    if settings.REMEDIATION_PROVIDER == "simulation":
        return SimulationProvider(settings=settings)
    return DockerProvider(settings=settings)
