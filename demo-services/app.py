"""Minimal demo microservice with optional chaos marker and bounded log writer."""

from __future__ import annotations

import logging
import os
import shutil
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI, Response
from prometheus_client import CONTENT_TYPE_LATEST, Gauge, generate_latest

SERVICE_NAME = os.getenv("SERVICE_NAME", "demo-service")
CHAOS_DIR = Path(os.getenv("CHAOS_DIR", "/chaos"))
DEMO_LOG_DIR = Path(os.getenv("DEMO_LOG_DIR", "/demo-logs"))
WRITE_LOGS = os.getenv("WRITE_LOGS", "0") == "1"
SENTINEL_FILENAME = ".selfheal-demo-volume"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger(SERVICE_NAME)

SERVICE_UP = Gauge("demo_service_up", "Whether the demo service is running.", ["service"])
VOLUME_USAGE_RATIO = Gauge(
    "demo_volume_usage_ratio",
    "Used/total ratio of the dedicated demo log volume.",
    ["service"],
)

SERVICE_UP.labels(service=SERVICE_NAME).set(1)


def _check_broken_marker() -> None:
    marker = CHAOS_DIR / f"{SERVICE_NAME}.broken"
    if marker.exists():
        logger.error("Persistent fault marker detected at %s; exiting with code 1.", marker)
        os._exit(1)


def _chaos_watcher() -> None:
    while True:
        _check_broken_marker()
        time.sleep(1.0)


def _log_writer_loop() -> None:
    try:
        DEMO_LOG_DIR.mkdir(parents=True, exist_ok=True)
        sentinel = DEMO_LOG_DIR / SENTINEL_FILENAME
        sentinel.write_text("selfheal-demo-volume\n", encoding="utf-8")
    except OSError as exc:
        logger.warning("Unable to initialize demo log dir %s: %s", DEMO_LOG_DIR, exc)
        return

    log_file = DEMO_LOG_DIR / "app.log"
    while True:
        try:
            ts = datetime.now(tz=UTC).isoformat()
            with log_file.open("a", encoding="utf-8") as handle:
                handle.write(f"[{ts}] INFO service={SERVICE_NAME} processed request status=200\n")
            usage = shutil.disk_usage(DEMO_LOG_DIR)
            ratio = usage.used / usage.total if usage.total else 0.0
            VOLUME_USAGE_RATIO.labels(service=SERVICE_NAME).set(round(ratio, 4))
        except OSError as exc:
            logger.warning("Demo log write error: %s", exc)
        time.sleep(2.0)


_check_broken_marker()

app = FastAPI(title=f"Demo Service - {SERVICE_NAME}", version="1.0.0")


@app.on_event("startup")
def on_startup() -> None:
    logger.info("Demo service '%s' starting (WRITE_LOGS=%s)", SERVICE_NAME, WRITE_LOGS)
    threading.Thread(target=_chaos_watcher, name="chaos-watcher", daemon=True).start()
    if WRITE_LOGS:
        threading.Thread(target=_log_writer_loop, name="log-writer", daemon=True).start()


@app.get("/")
def root() -> dict[str, str]:
    return {"service": SERVICE_NAME, "status": "running"}


@app.get("/health")
def health() -> dict[str, str]:
    return {"service": SERVICE_NAME, "status": "ok"}


@app.get("/metrics")
def metrics() -> Response:
    if WRITE_LOGS and DEMO_LOG_DIR.exists():
        try:
            usage = shutil.disk_usage(DEMO_LOG_DIR)
            ratio = usage.used / usage.total if usage.total else 0.0
            VOLUME_USAGE_RATIO.labels(service=SERVICE_NAME).set(round(ratio, 4))
        except OSError:
            pass
    return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)
