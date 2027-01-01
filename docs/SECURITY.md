# Security Model

## The Docker Socket Risk (Important)

Mounting `/var/run/docker.sock` directly into an application container is effectively **root
equivalent** on the Docker host: any bug or RCE in the app could start privileged containers, mount
the host root filesystem, or exfiltrate secrets.

### How This Platform Mitigates the Risk

1. **Docker Socket Proxy (`tecnativa/docker-socket-proxy:0.3.0`)**:
   - The backend **never** mounts `/var/run/docker.sock`.
   - Only `docker-proxy` mounts the socket (read-only).
   - `docker-proxy` runs on an **internal-only** Docker network (`docker-proxy-net`) with no external access.
   - Only minimal API flags are enabled: `CONTAINERS=1`, `POST=1`, `INFO=1`, `PING=1`,
     `ALLOW_START=1`, `ALLOW_STOP=1`, `ALLOW_RESTARTS=1`.
   - `EXEC=0`, `IMAGES=0`, `VOLUMES=0`, `NETWORKS=0`, `SECRETS=0`, `BUILD=0`, `SWARM=0`, `SYSTEM=0`.
2. **Strict Container Allowlist (`ALLOWED_CONTAINERS`)**:
   - Every container inspection, log fetch, start, or restart checks the target container against
     `ALLOWED_CONTAINERS` *before* calling the Docker SDK.
3. **No Shell Commands from User Input**:
   - The backend uses zero `subprocess` or shell calls. Operations go through typed Python SDKs and
     fixed lookup tables (`rules.py`).

## Authentication and Authorization

- **Alertmanager Webhook (`/api/v1/webhooks/alertmanager`)**: Protected by `WEBHOOK_SECRET`
  compared with `hmac.compare_digest` (constant time) via `Authorization: Bearer` or
  `X-Webhook-Secret`.
- **Admin Endpoints** (restart, logs, resolve, chaos): Protected by `ADMIN_TOKEN` via
  `Authorization: Bearer` with constant-time comparison.
- **Demo Mode Safety Check**: The app refuses to start when `APP_MODE=demo` and `ADMIN_TOKEN` is left
  at the default dev value.
- **CORS**: Wildcard `*` is rejected by Pydantic config validation. Only explicit origins listed in
  `CORS_ORIGINS` are allowed, with `allow_credentials=False`.

## Rate Limiting

Public demo endpoints (`/api/v1/demo/*`) are protected by an in-memory per-IP sliding-window rate
limiter (`DEMO_RATE_LIMIT_PER_MINUTE`, default 10 req/min). Excess requests receive `429 Too Many
Requests` with a `Retry-After` header. (Single-instance limiter; use Redis for multi-replica
deployments.)

## Secret Redaction

`app/core/redact.py` runs before:
- Writing any structured JSON log line to stdout.
- Sending incident context/logs to Ollama or a hosted LLM API.
- Sending descriptions/logs to JIRA.

It strips `Authorization` headers, `Bearer` tokens, `password=`/`token=`/`api_key=` assignments,
URL-embedded credentials, AWS keys, GitHub/OpenAI/Groq/Atlassian-style tokens, 32+ char hex strings,
private key blocks, email addresses, and the exact values of configured runtime secrets.

## Safe Disk / Log Rotation Guards

To ensure disk chaos tests and log rotation can **never** delete or fill anything on the host:
- Docker Compose mounts a dedicated 64 MB `tmpfs` volume at `/demo-logs`.
- `DockerProvider._validate_demo_volume()` refuses to run unless:
  1. The resolved path is not the filesystem root.
  2. The `.selfheal-demo-volume` sentinel file exists and is not a symlink.
  3. Total volume size is strictly under 512 MB.
- Symlinks and paths resolving outside `/demo-logs` are skipped.

## Container Hardening and Supply Chain

- Backend and demo-service Dockerfiles use multi-stage builds and run as non-root `appuser` (UID `10001`).
- Frontend serves static assets via `nginxinc/nginx-unprivileged:1.27-alpine` on port `8080`.
- Python, npm, and Docker image versions are pinned explicitly.
- `.env` and SQLite databases are gitignored; `.env.example` contains dummy placeholder values only.
- GitHub Actions runs `zricethezav/gitleaks:v8.30.1` with `.gitleaks.toml` on every push and pull request.
