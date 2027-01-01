"""Admin-only chaos endpoints for local Docker mode verification."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends

from app.api.v1.deps import get_provider, get_settings
from app.core.config import Settings
from app.core.errors import NotAllowedError, NotFoundError, UnknownServiceError
from app.core.security import require_admin
from app.providers.base import RemediationProvider
from app.providers.docker_provider import DockerProvider
from app.schemas.api import ChaosToggleRequest

router = APIRouter(
    prefix="/admin/chaos",
    tags=["chaos"],
    dependencies=[Depends(require_admin)],
)


def _require_docker(provider: RemediationProvider) -> DockerProvider:
    if not isinstance(provider, DockerProvider):
        raise NotFoundError("Chaos endpoints are only available in local Docker mode.")
    return provider


@router.post("/{name}/permanent-failure")
def toggle_permanent_failure(
    name: str,
    body: ChaosToggleRequest,
    provider: RemediationProvider = Depends(get_provider),
    settings: Settings = Depends(get_settings),
) -> dict[str, object]:
    _require_docker(provider)
    if name not in settings.service_map:
        raise UnknownServiceError(name)
    chaos_dir = Path(settings.CHAOS_DIR).resolve()
    if not chaos_dir.exists() or not chaos_dir.is_dir():
        raise NotAllowedError(f"Chaos directory '{chaos_dir}' does not exist.")
    marker = chaos_dir / f"{name}.broken"
    if chaos_dir not in marker.resolve().parents:
        raise NotAllowedError("Invalid chaos marker path.")
    if body.enabled:
        marker.write_text("broken\n", encoding="utf-8")
    else:
        marker.unlink(missing_ok=True)
    return {"service": name, "permanent_failure": body.enabled}


@router.post("/fill-disk")
def fill_demo_disk(provider: RemediationProvider = Depends(get_provider)) -> dict[str, object]:
    docker_provider = _require_docker(provider)
    result = docker_provider.fill_demo_volume(target_ratio=0.9)
    return {"status": "filled", **result}
