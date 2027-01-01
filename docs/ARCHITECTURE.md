# Architecture

This document describes the architecture, data model, alert-to-remediation flow, and key design
decisions of the **Self-Healing Server Monitoring Platform**.

## Component Diagram

```mermaid
flowchart LR
  subgraph Host["Docker Compose Stack (LOCAL mode)"]
    direction TB
    subgraph Demo["Demo Services (allowlisted)"]
      WA["web-api :8080"]
      PW["payment-worker :8080"]
      LW["log-writer :8080"]
    end

    VOL[("tmpfs demo-logs (64MB)")]
    CHAOS[("tmpfs chaos (1MB)")]

    LW --> VOL
    WA -.-> CHAOS
    PW -.-> CHAOS
    LW -.-> CHAOS

    NE["node_exporter :9100"]
    CA["cAdvisor :8080"]
    PROM["Prometheus :9090"]
    AM["Alertmanager :9093"]
    GRAF["Grafana :3001"]

    PROM -->|scrape 5s| WA
    PROM -->|scrape 5s| PW
    PROM -->|scrape 5s| LW
    PROM -->|scrape| NE
    PROM -->|scrape| CA
    PROM -->|scrape /metrics| BE
    GRAF --> PROM
    PROM -->|alerts| AM

    subgraph Core["Control Plane"]
      BE["FastAPI Backend :8000"]
      FE["React Dashboard :3000"]
      DB[("SQLite / PostgreSQL")]
      DP["docker-socket-proxy :2375"]
    end

    AM -->|"POST /api/v1/webhooks/alertmanager"| BE
    BE --> DB
    BE --> DP
    DP -->|read-only mount + minimal POST| SOCK[("/var/run/docker.sock")]
    BE -.->|rotate_logs| VOL
    BE -.->|admin chaos markers| CHAOS
    FE -->|REST API| BE
  end

  LLM["Ollama / Hosted LLM / Template"]
  JIRA["JIRA REST API v3 (or Mock)"]
  BE -->|redacted context| LLM
  BE -->|redacted issue| JIRA
```

## Sequence Diagram (Failure -> Recovery / Escalation)

```mermaid
sequenceDiagram
  autonumber
  participant Svc as Demo Service (web-api)
  participant Prom as Prometheus
  participant AM as Alertmanager
  participant API as FastAPI Webhook
  participant Eng as RemediationEngine
  participant Guard as CooldownGuard
  participant Prov as RemediationProvider
  participant Tkt as TicketService + LLM + JIRA
  participant DB as Database

  Svc--xProm: Scrape fails (up == 0 for 10s)
  Prom->>AM: Fire DemoServiceDown
  AM->>API: POST /api/v1/webhooks/alertmanager (Bearer secret)
  API-->>AM: 202 Accepted (BackgroundTask queued)
  API->>Eng: handle_alert(alert)
  Eng->>DB: Get or create active Incident by fingerprint
  Eng->>Eng: Lookup fixed rule by alertname (restart)
  Eng->>Prov: check_health(service)
  alt Already healthy
    Eng->>DB: Mark resolved or duplicate-after-recovery
  else Unhealthy
    Eng->>Guard: check(service, action, now)
    alt Cooldown active
      Eng->>DB: Record cooldown_skip event
    else Loop guard hit
      Eng->>DB: Set escalated + loop_guard event
      Eng->>Tkt: ensure_ticket(incident)
    else Allowed
      loop Attempt 1..MAX_RECOVERY_ATTEMPTS
        Eng->>Prov: restart_service(service)
        Eng->>Prov: check_health(service) x HEALTHCHECK_RETRIES
      end
      alt Verified healthy
        Eng->>DB: Set recovered, recovery_seconds, event
      else All attempts failed
        Eng->>DB: Set escalated
        Eng->>Tkt: Redact logs -> LLM summary -> JIRA/mock ticket
        Tkt->>DB: Insert Ticket (UNIQUE incident_id)
      end
    end
  end
```

## Data Model (ER Diagram)

```mermaid
erDiagram
  INCIDENTS ||--o{ INCIDENT_EVENTS : has
  INCIDENTS ||--o{ RECOVERY_ACTIONS : records
  INCIDENTS ||--o| TICKETS : escalates_to

  INCIDENTS {
    int id PK
    string fingerprint "indexed"
    string alert_name
    string service "indexed"
    string severity
    string status "open|remediating|recovered|escalated|resolved|observed"
    string summary
    string source "alertmanager|simulation|manual"
    bool simulated
    datetime started_at
    datetime resolved_at "nullable"
    float recovery_seconds "nullable"
    int attempts
    json labels
    datetime created_at
    datetime updated_at
  }

  INCIDENT_EVENTS {
    int id PK
    int incident_id FK
    datetime ts
    string kind
    text message
    json data
  }

  RECOVERY_ACTIONS {
    int id PK
    int incident_id FK
    string service "indexed"
    string action "restart|rotate_logs"
    int attempt_no
    datetime started_at
    datetime finished_at "nullable"
    bool success
    bool verified
    text error "nullable"
    bool simulated
  }

  TICKETS {
    int id PK
    int incident_id FK "UNIQUE"
    string key
    string url "nullable"
    bool mock
    string summary_provider
    text summary
    datetime created_at
  }
```

## Key Design Decisions and Trade-offs

| Decision | Why | Trade-off |
| --- | --- | --- |
| **Fully synchronous backend** | SQLAlchemy 2.0 sync, `def` FastAPI routes, sync Docker SDK, and sync `httpx` avoid async/sync mismatches and subtle event-loop blocking bugs. | Lower peak concurrency for I/O-heavy multi-tenant traffic (acceptable for a single-stack ops platform). |
| **One `RemediationProvider` interface** | `DockerProvider` and `SimulationProvider` sit behind the same ABC, so the engine, cooldown, ticketing, API, and UI code paths are identical in LOCAL and DEMO modes. | Simulation cannot reproduce real kernel/Docker networking faults; every simulated result is explicitly flagged `simulated=true`. |
| **Fixed rule table keyed by `alertname`** | Prevents webhook payloads from injecting arbitrary actions or container names via labels. | Adding a new automated action requires a code change and review (intentional safety gate). |
| **Fingerprint deduplication + DB `UNIQUE(incident_id)` on `tickets`** | Guarantees repeated Alertmanager notifications and concurrent threads cannot open duplicate tickets for one incident. | Requires alert `resolved` webhooks (or admin resolution) to close an escalated incident before a brand-new incident opens. |
| **Docker Socket Proxy (`docker-socket-proxy`)** | Isolates `/var/run/docker.sock` on an internal-only Docker network with minimal API permissions (`CONTAINERS=1`, `POST=1`, `EXEC=0`). | Still grants container start/stop/restart inside the proxy scope; mitigated further by `ALLOWED_CONTAINERS`. |
| **Dedicated small `tmpfs` volume for disk tests** | Disk fill/rotation tests never touch the host filesystem. Guarded by a sentinel file and a 512 MB size ceiling. | Volume contents disappear on stack teardown (`docker compose down -v`). |
