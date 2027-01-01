# Operations Runbook

## Start and Stop the Stack

```bash
# Start full local stack
docker compose up -d --build

# Check service status
docker compose ps

# Follow backend logs (structured JSON)
docker compose logs -f backend

# Stop and remove containers + tmpfs volumes
docker compose down -v
```

## Trigger and Observe Automatic Recovery (LOCAL mode)

1. Confirm `/ready` returns `{"status":"ready"}`:
   ```bash
   curl http://localhost:8000/ready
   ```
2. Stop a demo service:
   ```bash
   docker stop selfheal-web-api
   ```
3. Watch Prometheus (`http://localhost:9090/alerts`) fire `DemoServiceDown` after 10s.
4. Alertmanager sends the webhook after `group_wait` (5s).
5. The backend restarts `selfheal-web-api`, verifies HTTP 200 on `/health`, and marks the incident `recovered`.
6. Check the dashboard at `http://localhost:3000` or run:
   ```bash
   python scripts/e2e_recovery.py --scenario recover --service web-api
   ```

## Force a Recovery Failure and Deduplicated Ticket

```bash
# Enable persistent failure marker (replace token if changed)
curl -X POST http://localhost:8000/api/v1/admin/chaos/payment-worker/permanent-failure \
  -H "Authorization: Bearer dev-admin-token-change-me" \
  -H "Content-Type: application/json" \
  -d '{"enabled": true}'
```

The `payment-worker` container exits within 1s. The engine retries `MAX_RECOVERY_ATTEMPTS` (default 2)
times, fails verification, marks the incident `escalated`, and creates **one** ticket (JIRA if
configured, otherwise `MOCK-<incident_id>`).

### Clear the Chaos Marker and Restore Service

```bash
curl -X POST http://localhost:8000/api/v1/admin/chaos/payment-worker/permanent-failure \
  -H "Authorization: Bearer dev-admin-token-change-me" \
  -H "Content-Type: application/json" \
  -d '{"enabled": false}'

docker start selfheal-payment-worker
```

When Prometheus/Alertmanager sends the `resolved` webhook, the escalated incident automatically
transitions to `resolved` (keeping its ticket). You can also resolve manually:

```bash
curl -X POST http://localhost:8000/api/v1/incidents/<ID>/resolve \
  -H "Authorization: Bearer dev-admin-token-change-me"
```

## Trigger Demo Volume Full & Log Rotation

```bash
curl -X POST http://localhost:8000/api/v1/admin/chaos/fill-disk \
  -H "Authorization: Bearer dev-admin-token-change-me"
```

`DemoVolumeNearlyFull` fires when `demo_volume_usage_ratio > 0.8` for 10s. The engine deletes
`filler-*.bin` and rotated `*.log.[0-9]*` files inside `/demo-logs` and truncates `*.log` to the last
200 lines.

## Common Issues

| Symptom | Cause | Fix |
| --- | --- | --- |
| `failed to connect to the docker API` | Docker Desktop daemon is stopped. | Start Docker Desktop and wait until `docker info` succeeds. |
| Port 3000 / 3001 / 8000 / 9090 / 9093 already in use | Another process owns the port. | Stop the conflicting process or change the host port mapping in `docker-compose.yml`. |
| `ADMIN_TOKEN must be set to a non-default secret when APP_MODE=demo` | Running demo mode with default token. | Set a strong `ADMIN_TOKEN` environment variable. |
| Render UI shows "Waking up server…" | Render free web services sleep after ~15 min idle. | Wait 30-60s; the frontend automatically polls `/health` until ready. |
| `cAdvisor` missing container metrics on Docker Desktop Windows | Docker Desktop Linux VM restricts cgroup mounts. | Use Grafana/Prometheus host/service metrics or run on Linux; core self-healing works without cAdvisor. |
