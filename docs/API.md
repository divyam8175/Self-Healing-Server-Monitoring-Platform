# API Reference

All application endpoints live under `/api/v1`. Operational probes (`/health`, `/ready`, `/metrics`)
are served at root (with `/api/v1/health` aliased for convenience).

Interactive OpenAPI docs are available at `http://localhost:8000/docs`.

## Error Format

All errors return a consistent JSON envelope:

```json
{
  "error": {
    "code": "unauthorized",
    "message": "Valid admin bearer token required.",
    "request_id": "a654dc522f1f4893"
  }
}
```

## Authentication

- **Webhook secret**: `Authorization: Bearer <WEBHOOK_SECRET>` or `X-Webhook-Secret: <WEBHOOK_SECRET>`.
- **Admin token**: `Authorization: Bearer <ADMIN_TOKEN>`.
- **Demo endpoints**: Public when `REMEDIATION_PROVIDER=simulation`, rate-limited per IP (`DEMO_RATE_LIMIT_PER_MINUTE`). Returns `404` in Docker mode.

## System Endpoints

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/health` | None | Liveness probe (`{"status": "ok"}`). |
| `GET` | `/api/v1/health` | None | Alias for `/health`. |
| `GET` | `/ready` | None | Readiness probe: verifies DB `SELECT 1` and provider `ping()`. Returns `503` if unhealthy. |
| `GET` | `/metrics` | None | Prometheus scrape endpoint (`selfheal_recoveries_total`, `selfheal_recovery_duration_seconds`, `selfheal_open_incidents`). |
| `GET` | `/api/v1/config` | None | Active mode (`local`/`demo`), provider name, `simulated` boolean, version, cooldown, max attempts. |

## Webhooks

### `POST /api/v1/webhooks/alertmanager`
Auth: **Webhook secret**.

Request:
```json
{
  "version": "4",
  "status": "firing",
  "alerts": [
    {
      "status": "firing",
      "labels": {
        "alertname": "DemoServiceDown",
        "service": "web-api",
        "severity": "critical"
      },
      "annotations": {
        "summary": "Demo service web-api is down"
      },
      "startsAt": "2027-01-01T12:00:00Z",
      "fingerprint": "abc123"
    }
  ]
}
```

Response (`202 Accepted`):
```json
{ "accepted": 1 }
```

Processing happens in a FastAPI `BackgroundTask` so Alertmanager never times out waiting for
container restarts or health check retries.

## Services

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/api/v1/services` | None | Lists all monitored services with container name, status, health, detail, `simulated`, and `permanently_broken`. |
| `GET` | `/api/v1/services/{name}/logs?lines=100` | **Admin** | Returns recent container/simulated logs (`lines` 1-500). |
| `POST` | `/api/v1/services/{name}/restart` | **Admin** | Creates a `manual` incident and runs restart through the engine + cooldown guard. |

## Metrics & Statistics

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/api/v1/metrics/summary` | None | Latest CPU %, memory %, disk %, demo volume %, services up/total, `simulated`. |
| `GET` | `/api/v1/metrics/series?minutes=30` | None | Time-series data (`minutes` 1-180). |
| `GET` | `/api/v1/stats` | None | Total/open/recovered/escalated/resolved/observed counts, tickets created, success rate, MTTR, and recent recoveries. |

## Incidents

| Method | Path | Auth | Description |
| --- | --- | --- | --- |
| `GET` | `/api/v1/incidents?status=&service=&limit=50&offset=0` | None | Paginated incident list with ticket summary. |
| `GET` | `/api/v1/incidents/{id}` | None | Full incident detail including `events` timeline, `actions`, and `ticket`. |
| `POST` | `/api/v1/incidents/{id}/resolve` | **Admin** | Manually marks an incident as `resolved` and appends an audit event. |

## Demo Endpoints (Simulation Mode Only)

Rate-limited per IP (`429 Too Many Requests` with `Retry-After`). Returns `404` when running
`DockerProvider`.

| Method | Path | Description |
| --- | --- | --- |
| `POST` | `/api/v1/demo/services/{name}/break` | Simulates a recoverable crash. |
| `POST` | `/api/v1/demo/services/{name}/break-permanently` | Simulates a persistent fault that exhausts retries and creates a mock ticket. |
| `POST` | `/api/v1/demo/disk/fill` | Sets simulated demo volume usage to `92%`. |
| `POST` | `/api/v1/demo/reset` | Resets all simulated services and disk usage to healthy defaults. |

## Admin Chaos Endpoints (Local Docker Mode Only)

Auth: **Admin token**. Returns `404` when running `SimulationProvider`.

| Method | Path | Body | Description |
| --- | --- | --- | --- |
| `POST` | `/api/v1/admin/chaos/{name}/permanent-failure` | `{"enabled": true}` | Writes or removes `/chaos/<name>.broken`. Demo service exits with code 1 while marker exists. |
| `POST` | `/api/v1/admin/chaos/fill-disk` | — | Writes 4 MB filler files into the guarded demo `tmpfs` volume until usage >= 90%. |
