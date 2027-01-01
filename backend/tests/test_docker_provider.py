"""Tests for DockerProvider safety guards, allowlist, health checks, and log rotation."""

from __future__ import annotations

from collections import namedtuple
from pathlib import Path
from unittest.mock import MagicMock

import httpx
import pytest
import respx
from app.core.config import Settings
from app.core.errors import NotAllowedError, UnknownServiceError
from app.providers.docker_provider import SENTINEL_FILENAME, DockerProvider

DiskUsage = namedtuple("DiskUsage", ["total", "used", "free"])


def _make_docker_settings(tmp_path: Path, allowed: str = "selfheal-web-api") -> Settings:
    return Settings(
        APP_MODE="local",
        REMEDIATION_PROVIDER="docker",
        ALLOWED_CONTAINERS=allowed,
        DEMO_LOG_DIR=str(tmp_path),
        _env_file=None,  # type: ignore[call-arg]
    )


def test_unknown_service_rejected(tmp_path: Path) -> None:
    provider = DockerProvider(_make_docker_settings(tmp_path), docker_client=MagicMock())
    with pytest.raises(UnknownServiceError):
        provider.restart_service("evil-container")


def test_non_allowlisted_container_rejected(tmp_path: Path) -> None:
    mock_docker = MagicMock()
    provider = DockerProvider(
        _make_docker_settings(tmp_path, allowed="selfheal-other"), docker_client=mock_docker
    )
    with pytest.raises(NotAllowedError):
        provider.restart_service("web-api")
    mock_docker.containers.get.assert_not_called()


def test_exited_container_is_started(tmp_path: Path) -> None:
    container = MagicMock()
    container.status = "exited"
    mock_docker = MagicMock()
    mock_docker.containers.get.return_value = container

    provider = DockerProvider(_make_docker_settings(tmp_path), docker_client=mock_docker)
    result = provider.restart_service("web-api")
    assert result.success is True
    assert result.simulated is False
    container.start.assert_called_once()
    container.restart.assert_not_called()


def test_running_container_is_restarted(tmp_path: Path) -> None:
    container = MagicMock()
    container.status = "running"
    mock_docker = MagicMock()
    mock_docker.containers.get.return_value = container

    provider = DockerProvider(_make_docker_settings(tmp_path), docker_client=mock_docker)
    result = provider.restart_service("web-api")
    assert result.success is True
    container.restart.assert_called_once()


@respx.mock
def test_check_health_requires_running_and_http_200(tmp_path: Path) -> None:
    container = MagicMock()
    container.status = "running"
    mock_docker = MagicMock()
    mock_docker.containers.get.return_value = container
    respx.get("http://web-api:8080/health").mock(return_value=httpx.Response(200))

    with httpx.Client() as http:
        provider = DockerProvider(
            _make_docker_settings(tmp_path), docker_client=mock_docker, http_client=http
        )
        res = provider.check_health("web-api")
    assert res.healthy is True


def test_rotate_logs_refuses_without_sentinel(tmp_path: Path) -> None:
    provider = DockerProvider(_make_docker_settings(tmp_path), docker_client=MagicMock())
    result = provider.rotate_logs("web-api")
    assert result.success is False
    assert "sentinel" in (result.error or "").lower()


def test_rotate_logs_cleans_filler_and_truncates_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / SENTINEL_FILENAME).write_text("ok", encoding="utf-8")
    filler = tmp_path / "filler-1.bin"
    filler.write_bytes(b"x" * 1024)
    old_log = tmp_path / "app.log.1"
    old_log.write_text("old", encoding="utf-8")
    active_log = tmp_path / "app.log"
    active_log.write_text("\n".join(f"line-{i}" for i in range(300)) + "\n", encoding="utf-8")

    monkeypatch.setattr(
        "app.providers.docker_provider.shutil.disk_usage",
        lambda _p: DiskUsage(total=64 * 1024 * 1024, used=58 * 1024 * 1024, free=6 * 1024 * 1024),
    )

    provider = DockerProvider(_make_docker_settings(tmp_path), docker_client=MagicMock())
    result = provider.rotate_logs("web-api")
    assert result.success is True
    assert not filler.exists()
    assert not old_log.exists()
    assert len(active_log.read_text(encoding="utf-8").splitlines()) == 200
