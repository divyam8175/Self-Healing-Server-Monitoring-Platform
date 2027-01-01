"""Tests for environment configuration validation and URL normalization."""

from __future__ import annotations

import pytest
from app.core.config import DEFAULT_ADMIN_TOKEN, Settings, normalize_database_url
from pydantic import ValidationError


def test_normalize_postgres_urls() -> None:
    assert (
        normalize_database_url("postgres://user:pass@host/db")
        == "postgresql+psycopg://user:pass@host/db"
    )
    assert (
        normalize_database_url("postgresql://user:pass@host/db?sslmode=require")
        == "postgresql+psycopg://user:pass@host/db?sslmode=require"
    )
    assert normalize_database_url("sqlite:///./local.db") == "sqlite:///./local.db"
    assert normalize_database_url("") == "sqlite:///./selfheal.db"
    assert normalize_database_url("   ") == "sqlite:///./selfheal.db"


def test_cors_wildcard_rejected() -> None:
    with pytest.raises(ValidationError, match="wildcard"):
        Settings(CORS_ORIGINS="*", _env_file=None)  # type: ignore[call-arg]


def test_demo_mode_rejects_default_admin_token() -> None:
    with pytest.raises(ValidationError, match="ADMIN_TOKEN"):
        Settings(APP_MODE="demo", ADMIN_TOKEN=DEFAULT_ADMIN_TOKEN, _env_file=None)  # type: ignore[call-arg]


def test_demo_mode_selects_simulation_provider() -> None:
    cfg = Settings(APP_MODE="demo", ADMIN_TOKEN="strong-secret-token", _env_file=None)  # type: ignore[call-arg]
    assert cfg.REMEDIATION_PROVIDER == "simulation"


def test_local_mode_selects_docker_provider() -> None:
    cfg = Settings(APP_MODE="local", _env_file=None)  # type: ignore[call-arg]
    assert cfg.REMEDIATION_PROVIDER == "docker"
