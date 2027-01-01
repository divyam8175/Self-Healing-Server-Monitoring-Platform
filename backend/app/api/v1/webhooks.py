"""Alertmanager webhook ingestion endpoint."""

from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks, Depends, status

from app.api.v1.deps import get_engine
from app.core.security import verify_webhook
from app.schemas.api import AlertmanagerPayload, WebhookAcceptedOut
from app.services.remediation_engine import RemediationEngine

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.post(
    "/alertmanager",
    response_model=WebhookAcceptedOut,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[Depends(verify_webhook)],
)
def alertmanager_webhook(
    payload: AlertmanagerPayload,
    background_tasks: BackgroundTasks,
    engine: RemediationEngine = Depends(get_engine),
) -> WebhookAcceptedOut:
    """Accept authenticated Alertmanager webhook payloads and trigger remediation."""
    background_tasks.add_task(engine.handle_alertmanager_payload, payload)
    return WebhookAcceptedOut(accepted=len(payload.alerts))
