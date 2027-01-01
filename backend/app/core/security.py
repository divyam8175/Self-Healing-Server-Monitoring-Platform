"""Authentication helpers using constant-time secret comparison."""

from __future__ import annotations

import hmac

from fastapi import Depends, Header, Request

from app.core.config import Settings
from app.core.errors import AppError


def get_app_settings(request: Request) -> Settings:
    """Retrieve active Settings instance from app state."""
    return request.app.state.settings


def _extract_bearer(authorization: str | None) -> str | None:
    if not authorization:
        return None
    parts = authorization.split(" ", 1)
    if len(parts) == 2 and parts[0].lower() == "bearer":
        return parts[1].strip()
    return None


def require_admin(
    authorization: str | None = Header(default=None),
    settings: Settings = Depends(get_app_settings),
) -> None:
    """Require valid Bearer ADMIN_TOKEN header."""
    token = _extract_bearer(authorization)
    if not token or not hmac.compare_digest(token, settings.ADMIN_TOKEN):
        raise AppError(
            code="unauthorized",
            message="Valid admin bearer token required.",
            status_code=401,
        )


def verify_webhook(
    authorization: str | None = Header(default=None),
    x_webhook_secret: str | None = Header(default=None, alias="X-Webhook-Secret"),
    settings: Settings = Depends(get_app_settings),
) -> None:
    """Require valid webhook shared secret via Bearer token or X-Webhook-Secret."""
    candidate = _extract_bearer(authorization) or (
        x_webhook_secret.strip() if x_webhook_secret else None
    )
    if not candidate or not hmac.compare_digest(candidate, settings.WEBHOOK_SECRET):
        raise AppError(
            code="unauthorized",
            message="Valid webhook secret required.",
            status_code=401,
        )
