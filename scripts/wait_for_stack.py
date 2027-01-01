"""Wait until one or more HTTP URLs respond with HTTP 200."""

from __future__ import annotations

import argparse
import sys
import time
import urllib.error
import urllib.request


def wait_for_url(url: str, timeout: int) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=5) as resp:  # noqa: S310
                if 200 <= resp.status < 300:
                    print(f"[ok] {url} returned {resp.status}")
                    return True
        except (urllib.error.URLError, TimeoutError, OSError):
            pass
        time.sleep(2)
    print(f"[timeout] {url} did not become ready within {timeout}s", file=sys.stderr)
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Wait for HTTP endpoints to return 2xx.")
    parser.add_argument("urls", nargs="+", help="URLs to probe")
    parser.add_argument("--timeout", type=int, default=120, help="Per-URL timeout in seconds")
    args = parser.parse_args()

    for url in args.urls:
        if not wait_for_url(url, args.timeout):
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
