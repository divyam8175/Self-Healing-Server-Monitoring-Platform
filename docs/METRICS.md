# Measured Recovery Metrics

**Status: Not yet measured on this machine.**

The Docker daemon was unavailable during this build session, so the live Docker Compose end-to-end
recovery benchmark could not be executed locally. No synthetic or estimated numbers are included.

To measure real recovery times on a machine with Docker running:

```bash
docker compose up -d --build
python scripts/wait_for_stack.py http://localhost:8000/ready http://localhost:3000 --timeout 180
python scripts/measure_recovery.py --runs 5 --service web-api
```

That script runs `scripts/e2e_recovery.py --scenario recover` 5 times (spaced past the 30s cooldown)
and overwrites this file with real timestamps, environment details, per-run measurements, and
min/mean/median/max statistics.
