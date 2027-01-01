"""Versioned REST API v1."""

from fastapi import APIRouter

from app.api.v1 import chaos, demo, incidents, metrics, services, webhooks

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(webhooks.router)
api_router.include_router(services.router)
api_router.include_router(metrics.router)
api_router.include_router(incidents.router)
api_router.include_router(demo.router)
api_router.include_router(chaos.router)

__all__ = ["api_router"]
