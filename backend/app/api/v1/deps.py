"""Shared FastAPI dependencies for API v1 routes."""

from __future__ import annotations

from collections.abc import Generator

from fastapi import Request
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.providers.base import RemediationProvider
from app.services.remediation_engine import RemediationEngine


def get_db(request: Request) -> Generator[Session, None, None]:
    session_factory = request.app.state.session_factory
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


def get_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_provider(request: Request) -> RemediationProvider:
    return request.app.state.provider


def get_engine(request: Request) -> RemediationEngine:
    return request.app.state.engine
