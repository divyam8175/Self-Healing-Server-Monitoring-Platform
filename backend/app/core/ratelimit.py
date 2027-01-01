"""Thread-safe in-memory sliding-window rate limiter."""

from __future__ import annotations

import math
import threading
import time
from collections import deque

from fastapi import Request

from app.core.errors import RateLimitError


class SlidingWindowRateLimiter:
    """Per-key sliding window rate limiter."""

    def __init__(self, max_requests: int, window_seconds: float = 60.0) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def check(self, key: str, now: float | None = None) -> tuple[bool, int]:
        """Return (allowed, retry_after_seconds)."""
        current = time.monotonic() if now is None else now
        cutoff = current - self.window_seconds
        with self._lock:
            bucket = self._hits.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= self.max_requests:
                retry_after = max(1, math.ceil(self.window_seconds - (current - bucket[0])))
                return False, retry_after
            bucket.append(current)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


def client_ip(request: Request) -> str:
    """Extract client IP using first entry of X-Forwarded-For when present."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",", 1)[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


def enforce_demo_rate_limit(request: Request) -> None:
    """FastAPI dependency enforcing per-IP limit on public demo endpoints."""
    limiter: SlidingWindowRateLimiter = request.app.state.demo_rate_limiter
    allowed, retry_after = limiter.check(client_ip(request))
    if not allowed:
        raise RateLimitError(retry_after=retry_after)
