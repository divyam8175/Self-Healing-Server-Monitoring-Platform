"""FastAPI application factory and lifespan management."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app import __version__
from app.api.v1 import api_router
from app.api.v1 import health as health_router
from app.core.config import Settings, get_settings
from app.core.db import create_db_engine, create_session_factory
from app.core.errors import register_error_handlers
from app.core.logging import configure_logging
from app.core.middleware import RequestLoggingMiddleware
from app.core.ratelimit import SlidingWindowRateLimiter
from app.providers.factory import build_provider
from app.providers.simulation_provider import SimulationProvider
from app.services.remediation_engine import RemediationEngine
from app.services.simulator import SimulationMonitor
from app.services.ticket_service import TicketService

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    *,
    start_simulator: bool = True,
) -> FastAPI:
    """Create and configure a FastAPI application instance."""
    cfg = settings or get_settings()
    configure_logging(cfg.LOG_LEVEL, extra_secrets=cfg.secret_values)

    if cfg.using_default_webhook_secret:
        logger.warning("WEBHOOK_SECRET is using the default dev value. Change it for production.")
    if cfg.using_default_admin_token:
        logger.warning("ADMIN_TOKEN is using the default dev value. Change it for production.")

    engine_db = create_db_engine(cfg.DATABASE_URL)
    session_factory = create_session_factory(engine_db)
    provider = build_provider(cfg)
    ticket_service = TicketService(settings=cfg, provider=provider)
    remediation_engine = RemediationEngine(
        session_factory=session_factory,
        provider=provider,
        ticket_service=ticket_service,
        settings=cfg,
    )
    rate_limiter = SlidingWindowRateLimiter(
        max_requests=cfg.DEMO_RATE_LIMIT_PER_MINUTE,
        window_seconds=60.0,
    )
    simulator: SimulationMonitor | None = None
    if start_simulator and isinstance(provider, SimulationProvider):
        simulator = SimulationMonitor(provider=provider, engine=remediation_engine, settings=cfg)

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        logger.info(
            "Starting Self-Healing Server Monitoring Platform v%s (mode=%s, provider=%s)",
            __version__,
            cfg.APP_MODE,
            provider.name,
        )
        if simulator is not None:
            simulator.start()
        try:
            yield
        finally:
            if simulator is not None:
                simulator.stop()
            engine_db.dispose()

    app = FastAPI(
        title="Self-Healing Server Monitoring Platform",
        version=__version__,
        description=(
            "Automated monitoring, alert ingestion, safe remediation, verification, "
            "and deduplicated incident ticketing."
        ),
        lifespan=lifespan,
    )

    app.state.settings = cfg
    app.state.db_engine = engine_db
    app.state.session_factory = session_factory
    app.state.provider = provider
    app.state.ticket_service = ticket_service
    app.state.engine = remediation_engine
    app.state.demo_rate_limiter = rate_limiter
    app.state.simulator = simulator

    app.add_middleware(RequestLoggingMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Authorization", "Content-Type", "X-Webhook-Secret"],
    )

    register_error_handlers(app)
    app.include_router(health_router.router)
    app.include_router(api_router)
    return app


def get_default_app() -> FastAPI:
    return create_app()


app = create_app()
