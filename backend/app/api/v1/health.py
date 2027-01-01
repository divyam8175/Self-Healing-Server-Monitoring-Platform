"""Health, readiness, config, and Prometheus metrics endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from sqlalchemy import text
from sqlalchemy.orm import Session

from app import __version__
from app.api.v1.deps import get_db, get_provider, get_settings
from app.core.config import Settings
from app.providers.base import RemediationProvider
from app.schemas.api import ConfigOut

router = APIRouter(tags=["system"])


@router.get("/health")
@router.get("/api/v1/health")
def health() -> dict[str, str]:
    """Liveness probe."""
    return {"status": "ok"}


@router.get("/ready")
def ready(
    response: Response,
    db: Session = Depends(get_db),
    provider: RemediationProvider = Depends(get_provider),
) -> dict[str, object]:
    """Readiness probe verifying database connectivity and remediation provider."""
    db_ok = False
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False

    provider_ok = provider.ping()
    all_ok = db_ok and provider_ok
    if not all_ok:
        response.status_code = 503
    return {
        "status": "ready" if all_ok else "not_ready",
        "database": db_ok,
        "provider": provider_ok,
        "provider_name": provider.name,
        "simulated": provider.simulated,
    }


@router.get("/metrics")
def prometheus_metrics() -> Response:
    """Expose Prometheus metrics scraped by monitoring stack."""
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)


@router.get("/api/v1/config", response_model=ConfigOut)
def get_config(
    settings: Settings = Depends(get_settings),
    provider: RemediationProvider = Depends(get_provider),
) -> ConfigOut:
    """Public runtime mode metadata for the dashboard."""
    return ConfigOut(
        mode=settings.APP_MODE,
        provider=provider.name,
        simulated=provider.simulated,
        version=__version__,
        recovery_cooldown_seconds=settings.RECOVERY_COOLDOWN_SECONDS,
        max_recovery_attempts=settings.MAX_RECOVERY_ATTEMPTS,
    )
