"""Shared pytest fixtures for backend unit and API tests."""

from __future__ import annotations

from collections.abc import Generator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from app.core.config import Settings
from app.core.db import Base, create_db_engine, create_session_factory
from app.main import create_app
from app.providers.simulation_provider import SimulationProvider
from app.services.jira_client import JiraClient
from app.services.llm.chain import LLMChain
from app.services.remediation_engine import RemediationEngine
from app.services.ticket_service import TicketService
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker


class FakeClock:
    """Mutable UTC clock for deterministic cooldown and recovery duration tests."""

    def __init__(self, start: datetime | None = None) -> None:
        self.now = start or datetime(2027, 1, 1, 12, 0, 0, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.now

    def advance(self, seconds: float) -> datetime:
        from datetime import timedelta

        self.now = self.now + timedelta(seconds=seconds)
        return self.now


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    db_file = tmp_path / "test.db"
    return Settings(
        APP_MODE="demo",
        REMEDIATION_PROVIDER="simulation",
        DATABASE_URL=f"sqlite:///{db_file.as_posix()}",
        CORS_ORIGINS="http://localhost:5173",
        WEBHOOK_SECRET="test-webhook-secret-12345",
        ADMIN_TOKEN="test-admin-token-12345",
        RECOVERY_COOLDOWN_SECONDS=30,
        MAX_ACTIONS_PER_WINDOW=5,
        ACTION_WINDOW_SECONDS=900,
        MAX_RECOVERY_ATTEMPTS=2,
        HEALTHCHECK_RETRIES=2,
        HEALTHCHECK_INTERVAL_SECONDS=0.0,
        RECENT_RECOVERY_GRACE_SECONDS=90,
        DEMO_RATE_LIMIT_PER_MINUTE=3,
        LLM_PROVIDER="template",
        _env_file=None,  # type: ignore[call-arg]
    )


@pytest.fixture
def session_factory(test_settings: Settings) -> Generator[sessionmaker[Session], None, None]:
    engine = create_db_engine(test_settings.DATABASE_URL)
    Base.metadata.create_all(engine)
    factory = create_session_factory(engine)
    try:
        yield factory
    finally:
        engine.dispose()


@pytest.fixture
def sim_provider(test_settings: Settings) -> SimulationProvider:
    return SimulationProvider(test_settings, restart_delay_seconds=0.0, sleep_fn=lambda _s: None)


@pytest.fixture
def fake_clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def ticket_service(test_settings: Settings, sim_provider: SimulationProvider) -> TicketService:
    return TicketService(
        settings=test_settings,
        provider=sim_provider,
        jira_client=JiraClient(test_settings),
        llm_chain=LLMChain(test_settings),
    )


@pytest.fixture
def engine(
    session_factory: sessionmaker[Session],
    sim_provider: SimulationProvider,
    ticket_service: TicketService,
    test_settings: Settings,
    fake_clock: FakeClock,
) -> RemediationEngine:
    return RemediationEngine(
        session_factory=session_factory,
        provider=sim_provider,
        ticket_service=ticket_service,
        settings=test_settings,
        clock=fake_clock,
        sleep_fn=lambda _s: None,
    )


@pytest.fixture
def client(test_settings: Settings) -> Generator[TestClient, None, None]:
    app = create_app(test_settings, start_simulator=False)
    Base.metadata.create_all(app.state.db_engine)
    app.state.provider = SimulationProvider(
        test_settings, restart_delay_seconds=0.0, sleep_fn=lambda _s: None
    )
    app.state.ticket_service = TicketService(settings=test_settings, provider=app.state.provider)
    app.state.engine = RemediationEngine(
        session_factory=app.state.session_factory,
        provider=app.state.provider,
        ticket_service=app.state.ticket_service,
        settings=test_settings,
        sleep_fn=lambda _s: None,
    )
    with TestClient(app) as tc:
        yield tc
