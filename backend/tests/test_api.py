"""API tests for health, webhook auth/validation, incidents, demo rate limit, and migrations."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from app.core.config import Settings
from app.main import create_app
from fastapi.testclient import TestClient


def test_health_ready_and_config(client: TestClient) -> None:
    assert client.get("/health").status_code == 200
    assert client.get("/api/v1/health").json() == {"status": "ok"}

    ready = client.get("/ready")
    assert ready.status_code == 200
    assert ready.json()["status"] == "ready"

    cfg = client.get("/api/v1/config").json()
    assert cfg["mode"] == "demo"
    assert cfg["simulated"] is True


def test_webhook_auth_validation_and_processing(client: TestClient) -> None:
    payload = {
        "alerts": [
            {
                "status": "firing",
                "labels": {"alertname": "HostHighCPU", "service": "host", "severity": "warning"},
                "annotations": {"summary": "CPU spike"},
                "fingerprint": "api-fp-1",
            }
        ]
    }
    assert client.post("/api/v1/webhooks/alertmanager", json=payload).status_code == 401
    assert (
        client.post(
            "/api/v1/webhooks/alertmanager",
            json=payload,
            headers={"Authorization": "Bearer wrong-secret"},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/webhooks/alertmanager",
            json={"alerts": []},
            headers={"X-Webhook-Secret": "test-webhook-secret-12345"},
        ).status_code
        == 422
    )

    resp = client.post(
        "/api/v1/webhooks/alertmanager",
        json=payload,
        headers={"X-Webhook-Secret": "test-webhook-secret-12345"},
    )
    assert resp.status_code == 202
    assert resp.json() == {"accepted": 1}

    incidents = client.get("/api/v1/incidents").json()
    assert incidents["total"] == 1
    inc_id = incidents["items"][0]["id"]
    detail = client.get(f"/api/v1/incidents/{inc_id}").json()
    assert detail["status"] == "observed"
    assert len(detail["events"]) >= 1

    # Admin resolve requires token
    assert client.post(f"/api/v1/incidents/{inc_id}/resolve").status_code == 401
    resolved = client.post(
        f"/api/v1/incidents/{inc_id}/resolve",
        headers={"Authorization": "Bearer test-admin-token-12345"},
    )
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "resolved"


def test_demo_rate_limit(client: TestClient) -> None:
    for _ in range(3):
        assert client.post("/api/v1/demo/services/web-api/break").status_code == 200
    blocked = client.post("/api/v1/demo/services/web-api/break")
    assert blocked.status_code == 429
    assert "Retry-After" in blocked.headers


def test_demo_endpoints_hidden_in_docker_mode(tmp_path: Path) -> None:
    settings = Settings(
        APP_MODE="local",
        REMEDIATION_PROVIDER="docker",
        DATABASE_URL=f"sqlite:///{(tmp_path / 'local.db').as_posix()}",
        _env_file=None,  # type: ignore[call-arg]
    )
    app = create_app(settings, start_simulator=False)
    with TestClient(app) as tc:
        assert tc.post("/api/v1/demo/services/web-api/break").status_code == 404


def test_alembic_upgrade_head(tmp_path: Path) -> None:
    db_path = tmp_path / "alembic_test.db"
    backend_dir = Path(__file__).resolve().parent.parent
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_path.as_posix()}")
    command.upgrade(cfg, "head")
    assert db_path.exists()
