# Learning Guide (Hinglish) & Interview Q&A

Yeh guide pure project ko simple **Hinglish** mein samjhata hai taaki aap har component confidently
explain kar sako aur DevOps/Backend interviews mein strong answers de sako.

## Har Component Ka Simple Explanation

1. **Demo Services (`demo-services/app.py`)**
   - 3 chhote FastAPI microservices hain: `web-api`, `payment-worker`, `log-writer`.
   - Har service `/health` (200 OK) aur `/metrics` (Prometheus format) expose karti hai.
   - `log-writer` ek chhote 64 MB `tmpfs` volume (`/demo-logs`) mein logs likhta hai aur disk usage ratio report karta hai.
   - Chaos testing ke liye ek marker file (`/chaos/<service>.broken`) check hoti hai — agar file exist kare to container baar-baar exit(1) hota hai, taaki hum **persistent failure** aur **escalation** test kar sakein.

2. **Prometheus (`monitoring/prometheus/`)**
   - Har 5 second mein metrics pull (scrape) karta hai: services ka `up`, `node_exporter` se host CPU/RAM/disk, `cAdvisor` se container metrics, aur backend se custom recovery metrics.
   - `alerts.yml` mein rules likhe hain: `DemoServiceDown` (10s down), `DemoVolumeNearlyFull` (>80% for 10s), aur host alerts (observe-only).

3. **Alertmanager (`monitoring/alertmanager/`)**
   - Prometheus se aane wale alerts ko group aur deduplicate karta hai.
   - Bearer secret ke saath backend webhook (`POST /api/v1/webhooks/alertmanager`) ko call karta hai.
   - `send_resolved: true` ki wajah se jab service wapas healthy hoti hai to `resolved` notification bhi bhejta hai.

4. **Grafana (`monitoring/grafana/`)**
   - Pre-provisioned dashboard ke saath aata hai — manual setup ki zarurat nahi.
   - CPU, RAM, disk, container usage, demo volume gauge, aur recovery p50/p95 graph dikhata hai.

5. **Backend Control Plane (`backend/app/`)**
   - **FastAPI + Pydantic + SQLAlchemy + Alembic**: Synchronous design hai taaki code simple, readable aur bug-free rahe.
   - **RemediationProvider interface**: Ek common abstract base class hai jiske 2 implementations hain:
     - `DockerProvider` (LOCAL mode): Real Docker containers ko `docker-socket-proxy` ke through restart karta hai.
     - `SimulationProvider` (DEMO mode / Render): Memory mein services/metrics/crashes simulate karta hai (saare outputs `simulated=true` marked hote hain).
   - **RemediationEngine**: Alert receive karke fingerprint se incident deduplicate karta hai, fixed `rules.py` se action pick karta hai, cooldown/loop guard check karta hai, recovery run karke health check retries karta hai, aur failure par ticket banata hai.
   - **CooldownGuard**: DB rows dekh kar ensure karta hai ki service restart loop mein na phase (`RECOVERY_COOLDOWN_SECONDS` aur `MAX_ACTIONS_PER_WINDOW`).
   - **TicketService + LLMChain + JiraClient**: Pehle logs se secrets redact karta hai, phir `Ollama -> Hosted LLM -> Template` chain se root-cause summary likhta hai, aur `UNIQUE(incident_id)` DB constraint se guarantee karta hai ki ek incident ke liye sirf **ek** ticket bane.

6. **Docker Socket Proxy**
   - Backend ko directly `/var/run/docker.sock` dena risky hota hai (root-equivalent access).
   - Isliye ek beech mein proxy container lagaya hai jo sirf `CONTAINERS` start/stop/restart allow karta hai, aur `EXEC`/`VOLUMES`/`IMAGES` block rakhta hai.

7. **Frontend Dashboard (`frontend/`)**
   - React + TypeScript + Vite + Tailwind + Recharts dashboard.
   - Prominent badge dikhata hai: `DEMO MODE – simulated` ya `LOCAL – live Docker`.
   - Render free tier sleep hone par `"Waking up server…"` banner dikhata hai aur automatically `/health` poll karta hai.

8. **CI/CD (`ci.yml`) & Deployment (`render.yaml`)**
   - GitHub Actions push/PR par backend lint+tests, frontend lint+format+test+build, `gitleaks` secret scan, docker compose build, aur full E2E recovery/escalation tests run karta hai.
   - Render Blueprint backend ko DEMO mode mein aur frontend ko static site ke roop mein deploy karta hai, external Neon PostgreSQL ke saath.

---

## 20 Likely Interview Questions & Answers

1. **Q: Why didn't you just use Docker's `restart: always` instead of building this platform?**
   A: `restart: always` blindly restarts containers without health checks (HTTP 200), alerting, cooldown/loop visibility, log rotation, incident timeline, or escalation to JIRA with root-cause summaries when a failure is persistent.

2. **Q: Why did you use `docker-socket-proxy` instead of mounting `/var/run/docker.sock` in the backend?**
   A: Direct socket access gives full root-level control over the host. The proxy runs on an internal network and restricts the API to only container inspection/start/stop/restart (`EXEC=0`, `VOLUMES=0`, `IMAGES=0`).

3. **Q: How do you prevent infinite restart loops?**
   A: Two persisted guards in `CooldownGuard`: a per-service cooldown (`RECOVERY_COOLDOWN_SECONDS=30`) between actions, and a sliding-window cap (`MAX_ACTIONS_PER_WINDOW=5` per 15 min). Hitting the cap triggers `loop_guard`, escalates, and opens a ticket.

4. **Q: How do you guarantee no duplicate JIRA tickets for one open incident?**
   A: Three layers: (1) Alert fingerprint deduplication keeps firing alerts attached to the same active incident, (2) per-incident threading lock prevents in-process races, and (3) a database `UNIQUE(incident_id)` constraint on `tickets` prevents duplicates even across concurrent workers.

5. **Q: What happens when a previously escalated incident recovers later?**
   A: When Alertmanager sends a `resolved` webhook with the same fingerprint, `_handle_resolved` transitions the incident to `resolved` (while keeping its historical ticket row), so a future crash creates a fresh incident.

6. **Q: Why is the recovery action mapped from `alertname` instead of a webhook label?**
   A: Never trust external input to choose executable actions. A fixed allowlisted table (`rules.py`) ensures unknown or host alerts (`HostHighCPU`, `HostDiskSpaceLow`) are strictly observe-only.

7. **Q: How do you make disk-full remediation safe?**
   A: In Docker Compose it uses a dedicated 64 MB `tmpfs` volume. Code checks three invariants before touching any file: path isn't filesystem root, `.selfheal-demo-volume` sentinel exists, and total volume size is < 512 MB. Symlinks are skipped.

8. **Q: Why use the `RemediationProvider` abstract interface?**
   A: Render has no Docker socket. Behind one interface, `DockerProvider` executes real container restarts locally while `SimulationProvider` simulates state on Render, reusing 100% of the engine, DB, API, and UI code.

9. **Q: Why did you choose a synchronous FastAPI design?**
   A: The Docker Python SDK is sync and SQLAlchemy 2.0 sync sessions are simpler and avoid accidentally blocking an asyncio event loop. FastAPI runs `def` routes in a threadpool, which is clean and reliable for this workload.

10. **Q: How does Alertmanager authenticate to your webhook if it doesn't expand environment variables?**
    A: At container startup, Compose writes `$WEBHOOK_SECRET` into `/tmp/webhook_secret`, and `alertmanager.yml` uses `http_config.authorization.credentials_file` to load it as a Bearer token.

11. **Q: What happens if the LLM API is down or slow when creating a ticket?**
    A: `LLMChain` enforces a timeout (20s) and falls back cleanly: `Ollama -> Hosted OpenAI-compatible API -> deterministic template summary`, so ticketing never fails because of an LLM outage.

12. **Q: How do you prevent leaking secrets to the LLM or JIRA?**
    A: `redact_secrets()` strips Bearer/Basic headers, key-value credentials, AWS/GitHub/OpenAI/Atlassian tokens, embedded URL passwords, long hex strings, private keys, emails, and exact configured runtime secrets before logging or calling LLM/JIRA.

13. **Q: How does the webhook avoid timing out Alertmanager?**
    A: `POST /api/v1/webhooks/alertmanager` validates auth and payload, queues processing via FastAPI `BackgroundTasks`, and immediately returns `202 Accepted`.

14. **Q: Why use both `/health` and `/ready` endpoints?**
    A: `/health` is a lightweight liveness probe (is the process alive?). `/ready` checks dependencies (DB `SELECT 1` and provider `ping()`), returning `503` if the service cannot safely handle traffic.

15. **Q: How does your app handle PostgreSQL on Neon vs SQLite locally?**
    A: Both work via `DATABASE_URL`. `normalize_database_url()` converts `postgres://` / `postgresql://` to `postgresql+psycopg://` for psycopg v3. Alembic uses `render_as_batch=True` for SQLite compatibility.

16. **Q: Why not use Render's free PostgreSQL?**
    A: Render's free PostgreSQL expires after 30 days. Using Neon's free tier via `DATABASE_URL` provides persistent storage.

17. **Q: How does the frontend handle Render free-tier cold starts?**
    A: `useServerStatus()` probes `/health`. If it fails or takes >3s, it displays a `"Waking up server…"` banner and retries every 3s for up to 120s before showing an offline state with a Retry button.

18. **Q: What are the limitations of the current rate limiter?**
    A: `SlidingWindowRateLimiter` is in-memory per process. With multiple backend replicas behind a load balancer, limits wouldn't be shared — you'd move counters to Redis.

19. **Q: How did you verify the whole system end-to-end?**
    A: `scripts/e2e_recovery.py` tests two real Docker scenarios: `recover` (stops container, waits for Alertmanager -> webhook -> restart -> verified health) and `fail` (injects persistent marker, confirms escalation + exactly 1 ticket even after repeat alerts).

20. **Q: What would you add next for production scale?**
    A: Multi-host support via Kubernetes Operator / API instead of Docker socket, Redis-backed distributed locks and rate limiting, mTLS between Prometheus/Alertmanager/backend, and OpenTelemetry tracing.
