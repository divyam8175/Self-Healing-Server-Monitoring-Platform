# Self-Healing Server Monitoring Platform

A production-style monitoring and automated remediation platform that detects crashed services and
full demo volumes via Prometheus + Alertmanager, executes safe allowlisted recovery actions with
cooldown and health verification, escalates persistent failures to **one** deduplicated JIRA (or mock)
ticket with a redacted LLM root-cause summary, and displays everything on a React dashboard.

## Problem

Servers and microservices fail silently and stay down until an engineer notices and manually restarts
them or clears disk space. Simple `restart: always` policies mask persistent failures and create
infinite restart loops with no audit trail, alerting, or ticket escalation.

## Features

- **Real-time monitoring** of host CPU, memory, disk, container resources, demo log volume, and
  service health (Prometheus, Alertmanager, Grafana, `node_exporter`, `cAdvisor`).
- **Automated webhook remediation** (`POST /api/v1/webhooks/alertmanager`):
  - `DemoServiceDown` -> restart crashed allowlisted container.
  - `DemoVolumeNearlyFull` -> rotate logs & clean filler files inside the guarded 64 MB `tmpfs` volume.
  - `HostHighCPU`, `HostHighMemory`, `HostDiskSpaceLow` -> **observe-only** (never modifies the host).
- **Safe verification & loop protection**:
  - Health-check retries after every action.
  - Persisted per-service cooldown (`RECOVERY_COOLDOWN_SECONDS`) and sliding-window loop guard
    (`MAX_ACTIONS_PER_WINDOW`).
- **Deduplicated escalation ticketing**:
  - On persistent failure or loop guard trip, creates **at most one** JIRA ticket (or `MOCK-<id>`
    when credentials are unset), enforced by fingerprint deduplication, per-incident lock, and a
    database `UNIQUE(incident_id)` constraint.
  - Redacts secrets from logs before calling the LLM or JIRA.
  - LLM provider chain: `Ollama (local) -> Hosted OpenAI-compatible API -> Deterministic template`.
- **Two run modes behind one `RemediationProvider` interface**:
  - **LOCAL mode**: `DockerProvider` restarts real Docker containers via `docker-socket-proxy`.
  - **DEMO mode (Render)**: `SimulationProvider` simulates services, metrics, faults, and recovery
    with an explicit `DEMO MODE – simulated` badge. Never presents simulated results as real.
- **Web dashboard** showing services, CPU/memory/demo-volume charts, MTTR and recovery-time chart,
  incident timeline, recovery actions, ticket summaries, and a Render cold-start `"Waking up server…"` banner.

## Architecture

```mermaid
flowchart LR
  subgraph Stack["LOCAL Docker Compose Stack"]
    DS["Demo Services\n(web-api, payment-worker, log-writer)"]
    NE["node_exporter"]
    CA["cAdvisor"]
    PROM["Prometheus :9090"]
    AM["Alertmanager :9093"]
    GRAF["Grafana :3001"]
    BE["FastAPI Backend :8000"]
    FE["React Dashboard :3000"]
    DP["docker-socket-proxy"]
    DB[("SQLite / PostgreSQL")]
    VOL[("tmpfs /demo-logs (64MB)")]

    PROM -->|scrape 5s| DS
    PROM -->|scrape| NE
    PROM -->|scrape| CA
    PROM -->|scrape /metrics| BE
    GRAF --> PROM
    PROM -->|alerts| AM
    AM -->|webhook + secret| BE
    BE --> DB
    BE --> DP
    DP -.->|minimal API| DS
    BE -.->|safe rotate| VOL
    FE -->|REST /api/v1| BE
  end

  LLM["Ollama / Hosted LLM / Template"]
  JIRA["JIRA REST API v3 / Mock"]
  BE -->|redacted logs| LLM
  BE -->|redacted issue| JIRA
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for sequence diagrams, ER diagram, and design trade-offs.

## Tech Stack (Pinned Versions)

| Layer | Technologies |
| --- | --- |
| **Backend** | Python 3.12 (`3.14` local dev verified), FastAPI `0.170.9`, Uvicorn `0.58.0`, Pydantic `2.14.4`, `pydantic-settings` `2.16.4`, SQLAlchemy `2.1.10`, Alembic `1.20.1`, `httpx` `0.29.0`, `docker` `7.2.0`, `prometheus-client` `0.27.0`, `psycopg[binary]` `3.3.11`, `pytest` `9.2.0`, `respx` `0.23.1`, `ruff` `0.17.8` |
| **Frontend** | React `19.3.1`, TypeScript `6.0.3`, Vite `8.4.6`, Tailwind CSS `4.3.5`, React Router `7.18.8`, Recharts `3.11.3`, Vitest `5.1.2`, ESLint `10.17.0`, Prettier `3.10.3` |
| **Monitoring** | Prometheus `v3.2.1`, Alertmanager `v0.28.1`, Grafana `11.6.0`, `node_exporter` `v1.9.0`, `cAdvisor` `v0.51.0` |
| **Infra** | Docker, Docker Compose, `docker-socket-proxy` `0.3.0`, `nginx-unprivileged` `1.27-alpine`, Ollama `0.6.2` (optional `llm` profile), GitHub Actions, Render + Neon PostgreSQL |

## Folder Structure

```text
Self-Healing-Server-Monitoring-Platform/
├── backend/
│   ├── app/
│   │   ├── api/v1/        # REST endpoints (webhooks, services, metrics, incidents, demo, chaos)
│   │   ├── core/          # config, db, logging, redact, security, ratelimit, errors, middleware
│   │   ├── models/        # SQLAlchemy 2.0 ORM models
│   │   ├── providers/     # RemediationProvider ABC, DockerProvider, SimulationProvider
│   │   ├── schemas/       # Pydantic v2 schemas
│   │   ├── services/      # engine, rules, cooldown, incident_service, ticket_service, jira, llm/
│   │   └── main.py
│   ├── alembic/           # migrations (0001_initial)
│   ├── tests/             # unit, provider, API, migration tests
│   ├── Dockerfile
│   ├── pyproject.toml
│   ├── requirements.txt
│   └── requirements-dev.txt
├── frontend/
│   ├── src/               # api, components, hooks, pages, types
│   ├── tests/             # Vitest component tests
│   ├── Dockerfile
│   ├── nginx.conf
│   └── package.json
├── demo-services/         # web-api, payment-worker, log-writer app + Dockerfile
├── monitoring/
│   ├── prometheus/        # prometheus.yml, alerts.yml
│   ├── alertmanager/      # alertmanager.yml
│   └── grafana/           # provisioned datasource + dashboard JSON
├── scripts/               # wait_for_stack.py, e2e_recovery.py, measure_recovery.py
├── docs/                  # ARCHITECTURE, API, RUNBOOK, SECURITY, LEARNING, METRICS
├── .github/workflows/ci.yml
├── docker-compose.yml
├── render.yaml
├── Makefile
├── .env.example
├── .gitignore
├── LICENSE
└── README.md
```

## Quick Start (LOCAL Mode)

```bash
cp .env.example .env   # Optional; docker-compose.yml has safe local defaults
docker compose up -d --build
```

Open:
- **Dashboard**: http://localhost:3000
- **Backend OpenAPI Docs**: http://localhost:8000/docs
- **Prometheus**: http://localhost:9090
- **Alertmanager**: http://localhost:9093
- **Grafana**: http://localhost:3001 (admin / `GF_SECURITY_ADMIN_PASSWORD`, default `admin-change-me`)

To enable local Ollama LLM summaries:

```bash
docker compose --profile llm up -d --build
```

## Environment Variables

| Variable | Default | Description |
| --- | --- | --- |
| `APP_MODE` | `local` | Run mode: `local` or `demo`. |
| `REMEDIATION_PROVIDER` | *(from mode)* | `docker` or `simulation` (defaults to `docker` in `local`, `simulation` in `demo`). |
| `DATABASE_URL` | `sqlite:///./selfheal.db` | SQLite or PostgreSQL URL (`postgres://` / `postgresql://` auto-normalized to `postgresql+psycopg://`). |
| `CORS_ORIGINS` | `http://localhost:5173,http://localhost:3000` | Explicit comma-separated origins (wildcard `*` rejected). |
| `WEBHOOK_SECRET` | `dev-webhook-secret-change-me` | Shared secret verified on `/api/v1/webhooks/alertmanager`. |
| `ADMIN_TOKEN` | `dev-admin-token-change-me` | Bearer token for admin endpoints. **Startup fails in `demo` mode if left as default.** |
| `MONITORED_SERVICES` | `web-api\|selfheal-web-api\|...` | Comma-separated `name\|container_name\|health_url` definitions. |
| `ALLOWED_CONTAINERS` | `selfheal-web-api,selfheal-payment-worker,selfheal-log-writer` | Strict Docker container allowlist. |
| `DOCKER_HOST` | `tcp://docker-proxy:2375` | Docker API endpoint (points to `docker-socket-proxy`). |
| `PROMETHEUS_URL` | `http://prometheus:9090` | Prometheus base URL for metrics queries in `local` mode. |
| `DEMO_LOG_DIR` | `/demo-logs` | Path to the dedicated small `tmpfs` volume for log rotation. |
| `CHAOS_DIR` | `/chaos` | Shared `tmpfs` path for persistent-fault marker files. |
| `RECOVERY_COOLDOWN_SECONDS` | `30` | Minimum seconds between recovery actions for the same service/action. |
| `MAX_ACTIONS_PER_WINDOW` | `5` | Maximum recovery actions per service within `ACTION_WINDOW_SECONDS`. |
| `ACTION_WINDOW_SECONDS` | `900` | Sliding window for loop guard (seconds). |
| `MAX_RECOVERY_ATTEMPTS` | `2` | Retries per incident before escalating to a ticket. |
| `HEALTHCHECK_RETRIES` | `5` | Health check polls after each recovery action. |
| `HEALTHCHECK_INTERVAL_SECONDS` | `3.0` | Seconds between verification health check polls. |
| `RECENT_RECOVERY_GRACE_SECONDS` | `90` | Grace window for duplicate alerts arriving right after a recovery. |
| `SIM_TICK_SECONDS` | `5.0` | Background metric/alert tick interval in `demo` mode. |
| `DEMO_RATE_LIMIT_PER_MINUTE` | `10` | Per-IP request limit on public `/api/v1/demo/*` endpoints. |
| `LOG_LEVEL` | `INFO` | Structured JSON log level. |
| `LLM_PROVIDER` | `auto` | `auto` (`ollama -> hosted -> template`), `ollama`, `hosted`, or `template`. |
| `OLLAMA_URL` | `""` | Ollama base URL (e.g. `http://ollama:11434`). |
| `OLLAMA_MODEL` | `llama3.2:1b` | Ollama model name. |
| `LLM_API_BASE_URL` | `""` | OpenAI-compatible free-tier base URL (e.g. Groq or Gemini). |
| `LLM_API_KEY` | `""` | API key for hosted LLM provider. |
| `LLM_MODEL` | `""` | Model name for hosted LLM provider. |
| `LLM_TIMEOUT_SECONDS` | `20.0` | HTTP timeout for LLM calls. |
| `JIRA_BASE_URL` | `""` | JIRA Cloud site URL (e.g. `https://your-org.atlassian.net`). |
| `JIRA_EMAIL` | `""` | JIRA account email. |
| `JIRA_API_TOKEN` | `""` | JIRA API token. Mock mode (`MOCK-<id>`) is used if any of the 4 JIRA vars are missing. |
| `JIRA_PROJECT_KEY` | `""` | Target JIRA project key. |
| `JIRA_ISSUE_TYPE` | `Task` | JIRA issue type name. |
| `GF_SECURITY_ADMIN_PASSWORD` | `admin-change-me` | Grafana admin password (Docker Compose). |
| `VITE_API_BASE_URL` | `""` | Backend URL baked into frontend build (empty in Docker Compose; set on Render). |

## LOCAL vs DEMO Mode

- **LOCAL mode (`DockerProvider`)**: Runs full Docker Compose stack. Stopping a demo container fires
  real Prometheus/Alertmanager alerts and triggers real container restarts via `docker-socket-proxy`.
- **DEMO mode (`SimulationProvider`)**: Used on Render where there is no Docker socket. Services,
  metrics, crashes, and recovery are simulated in memory and clearly labelled with a prominent amber
  `DEMO MODE – simulated` badge, `Simulated` tags on service cards, and `simulated: true` in API
  responses.

## How to Break and Recover a Service

### LOCAL Mode (Real Docker Recovery)

```bash
docker stop selfheal-web-api
# Wait ~20-40s -> Prometheus fires DemoServiceDown -> Alertmanager -> backend restarts container
# Watch live on http://localhost:3000 or run:
python scripts/e2e_recovery.py --scenario recover --service web-api
```

### Forced Failure -> Single Deduplicated Ticket

```bash
curl -X POST http://localhost:8000/api/v1/admin/chaos/payment-worker/permanent-failure \
  -H "Authorization: Bearer dev-admin-token-change-me" \
  -H "Content-Type: application/json" \
  -d '{"enabled": true}'
# Retries exhaust -> status=escalated -> ONE ticket created (JIRA or MOCK-<id>)
```

Clear the fault marker afterward (see [docs/RUNBOOK.md](docs/RUNBOOK.md)).

### DEMO Mode (Dashboard Buttons)

Click **Break `web-api`**, **Permanent Fail**, **Fill Demo Disk**, or **Reset All** right on the
dashboard.

## Testing & Verification

### Linux / macOS (`make`)

```bash
make install
make lint
make test
make e2e
make measure
```

### Windows PowerShell (without `make`)

```powershell
# Backend
cd backend
.\.venv\Scripts\ruff.exe check .
.\.venv\Scripts\ruff.exe format --check .
.\.venv\Scripts\pytest.exe -q --cov=app

# Frontend
cd ..\frontend
npm run lint
npm run format:check
npm test
npm run build

# E2E & Recovery Benchmark (requires Docker Desktop running)
cd ..
python scripts/e2e_recovery.py --scenario recover --service web-api
python scripts/e2e_recovery.py --scenario fail --service payment-worker
python scripts/measure_recovery.py --runs 5
```

See [docs/METRICS.md](docs/METRICS.md) for measured recovery times.

## Render Deployment (DEMO Mode + Neon PostgreSQL)

Render's free web services do not expose a Docker socket, and Render's free PostgreSQL expires after
30 days. This blueprint deploys the backend in **DEMO mode** backed by **Neon** free PostgreSQL and
the frontend as a static site with SPA routing:

1. **Create a Neon database**: Sign up at Neon, create a project, and copy the pooled connection
   string (`postgresql://...?sslmode=require`).
2. **Deploy Blueprint on Render**:
   - Push this repo to GitHub.
   - Go to **Render Dashboard -> New -> Blueprint** and connect this repository.
   - Render detects `render.yaml` (`selfheal-backend` + `selfheal-frontend`).
3. **Fill in the `sync: false` environment variables**:
   - `selfheal-backend`:
     - `DATABASE_URL`: your Neon pooled connection string.
     - `CORS_ORIGINS`: `https://selfheal-frontend.onrender.com` (or your actual Render frontend URL).
     - Optional: `LLM_API_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, and `JIRA_*` variables.
   - `selfheal-frontend`:
     - `VITE_API_BASE_URL`: `https://selfheal-backend.onrender.com` (or your actual Render backend URL).
4. **Apply and redeploy frontend if needed**: If Render assigns different URLs on first deploy,
   update `CORS_ORIGINS` and `VITE_API_BASE_URL`, then trigger a **Manual Deploy** on
   `selfheal-frontend` (Vite bakes `VITE_API_BASE_URL` at build time).
5. **Retrieve generated secrets**: `ADMIN_TOKEN` and `WEBHOOK_SECRET` are auto-generated; view them
   under `selfheal-backend -> Environment`.
6. **Cold starts**: Free Render web services sleep after ~15 minutes of inactivity. The dashboard
   automatically detects slow/failed `/health` probes, displays a `"Waking up server…"` banner, and
   retries until ready.

### Live URLs

- Backend: *To be added after deployment*
- Frontend: *To be added after deployment*

## Screenshots

*No screenshots captured in this environment (Docker Desktop daemon was unavailable during build).
Capture and place dashboard screenshots under `docs/screenshots/` after running locally or deploying.*

## Limitations

- In-memory rate limiter (`SlidingWindowRateLimiter`) and per-service locks are single-instance only.
- `cAdvisor` may not report container cgroup metrics cleanly on Docker Desktop for Windows.
- Render deployment runs in simulated `DEMO` mode (no Docker socket).
- Demo volume `tmpfs` contents reset when `docker compose down -v` runs.

## Future Work

- Multi-host/Kubernetes remediation provider using Kubernetes API instead of Docker socket.
- Redis-backed distributed rate limiting and locks for multi-replica backends.
- mTLS between Prometheus, Alertmanager, and the backend webhook.
- Slack/Teams/PagerDuty notification adapters alongside JIRA.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [API Reference](docs/API.md)
- [Operations Runbook](docs/RUNBOOK.md)
- [Security Model](docs/SECURITY.md)
- [Learning Guide (Hinglish) & 20 Interview Q&A](docs/LEARNING.md)
- [Measured Recovery Metrics](docs/METRICS.md)

## License

MIT — see [LICENSE](LICENSE).
