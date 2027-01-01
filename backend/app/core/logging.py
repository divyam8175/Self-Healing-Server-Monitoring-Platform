"""Structured JSON logging with automatic request ID and secret redaction."""

from __future__ import annotations

import json
import logging
import sys
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

from app.core.redact import redact_secrets

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")
_configured_secrets: tuple[str, ...] = ()

_STANDARD_ATTRS = frozenset(
    {
        "args",
        "asctime",
        "created",
        "exc_info",
        "exc_text",
        "filename",
        "funcName",
        "levelname",
        "levelno",
        "lineno",
        "module",
        "msecs",
        "message",
        "msg",
        "name",
        "pathname",
        "process",
        "processName",
        "relativeCreated",
        "stack_info",
        "thread",
        "threadName",
        "taskName",
    }
)


class JsonFormatter(logging.Formatter):
    """Render log records as single-line redacted JSON objects."""

    def format(self, record: logging.LogRecord) -> str:
        message = redact_secrets(record.getMessage(), _configured_secrets)
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": message,
            "request_id": request_id_var.get(),
        }
        extra: dict[str, Any] = {}
        for key, value in record.__dict__.items():
            if key in _STANDARD_ATTRS or key.startswith("_"):
                continue
            if isinstance(value, str):
                extra[key] = redact_secrets(value, _configured_secrets)
            else:
                extra[key] = value
        if extra:
            payload["extra"] = extra
        if record.exc_info:
            exc_text = self.formatException(record.exc_info)
            payload["exc"] = redact_secrets(exc_text, _configured_secrets)
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO", extra_secrets: list[str] | None = None) -> None:
    """Configure root logger for structured JSON output to stdout."""
    global _configured_secrets
    _configured_secrets = tuple(extra_secrets or [])

    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())

    root = logging.getLogger()
    root.handlers.clear()
    root.addHandler(handler)
    root.setLevel(getattr(logging, level.upper(), logging.INFO))

    for noisy in ("uvicorn.access", "httpx", "httpcore"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
