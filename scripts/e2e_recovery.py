"""End-to-end verification script for LOCAL Docker mode.

Scenarios:
  - recover: stop an allowlisted demo container, wait for Alertmanager webhook,
             automatic restart, verification, and incident status=recovered.
  - fail: enable persistent fault marker via admin chaos API, stop container,
          wait for escalation and ticket creation, wait for alert repeat,
          confirm exactly one ticket exists, then clean up.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request

ALLOWED_SERVICES = {
    "web-api": "selfheal-web-api",
    "payment-worker": "selfheal-payment-worker",
    "log-writer": "selfheal-log-writer",
}


def _http_json(
    url: str,
    *,
    method: str = "GET",
    body: dict[str, object] | None = None,
    headers: dict[str, str] | None = None,
    timeout: int = 10,
) -> dict[str, object]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req_headers = dict(headers or {})
    if data is not None:
        req_headers.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)  # noqa: S310
    with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310
        return json.loads(resp.read().decode("utf-8"))


def _wait_ready(base_url: str, timeout: int = 60) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            data = _http_json(f"{base_url}/ready", timeout=5)
            if data.get("status") == "ready":
                return
        except Exception:
            pass
        time.sleep(2)
    raise RuntimeError(f"Backend {base_url}/ready did not become ready in {timeout}s")


def _docker_run(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        ["docker", *args],
        check=True,
        capture_output=True,
        text=True,
    )


def _container_running(container: str) -> bool:
    out = _docker_run(["inspect", "-f", "{{.State.Status}}", container])
    return out.stdout.strip() == "running"


def _latest_incident_id(base_url: str, service: str) -> int:
    data = _http_json(f"{base_url}/api/v1/incidents?service={service}&limit=1")
    items = data.get("items", [])
    if not items:
        return 0
    return int(items[0]["id"])


def run_recover(base_url: str, service: str, timeout: int) -> dict[str, object]:
    container = ALLOWED_SERVICES[service]
    _wait_ready(base_url)
    before_id = _latest_incident_id(base_url, service)

    started = time.monotonic()
    _docker_run(["stop", container])

    deadline = started + timeout
    while time.monotonic() < deadline:
        data = _http_json(f"{base_url}/api/v1/incidents?service={service}&limit=5")
        for inc in data.get("items", []):
            inc_id = int(inc["id"])
            if inc_id > before_id and inc.get("status") == "recovered":
                stop_to_recovered = round(time.monotonic() - started, 2)
                if not _container_running(container):
                    raise RuntimeError(f"Incident {inc_id} recovered, but {container} not running")
                result = {
                    "scenario": "recover",
                    "service": service,
                    "incident_id": inc_id,
                    "detect_to_recovered_s": inc.get("recovery_seconds"),
                    "stop_to_recovered_s": stop_to_recovered,
                }
                print(json.dumps(result))
                return result
        time.sleep(2)

    raise TimeoutError(f"Service '{service}' did not auto-recover within {timeout}s")


def run_fail(base_url: str, service: str, admin_token: str, timeout: int) -> dict[str, object]:
    container = ALLOWED_SERVICES[service]
    auth = {"Authorization": f"Bearer {admin_token}"}
    _wait_ready(base_url)
    before_id = _latest_incident_id(base_url, service)

    try:
        _http_json(
            f"{base_url}/api/v1/admin/chaos/{service}/permanent-failure",
            method="POST",
            body={"enabled": True},
            headers=auth,
        )
        deadline = time.monotonic() + timeout
        escalated_id: int | None = None
        ticket_key: str | None = None
        while time.monotonic() < deadline:
            data = _http_json(f"{base_url}/api/v1/incidents?service={service}&limit=5")
            for inc in data.get("items", []):
                inc_id = int(inc["id"])
                if inc_id > before_id and inc.get("status") == "escalated" and inc.get("ticket"):
                    escalated_id = inc_id
                    ticket_key = str(inc["ticket"]["key"])
                    break
            if escalated_id is not None:
                break
            time.sleep(2)

        if escalated_id is None:
            raise TimeoutError(f"Forced failure did not escalate with ticket in {timeout}s")

        # Wait past one alert repeat interval to verify no duplicate ticket is created
        time.sleep(40)
        after = _http_json(f"{base_url}/api/v1/incidents?service={service}&limit=20")
        tickets = [
            inc["ticket"]["key"]
            for inc in after.get("items", [])
            if int(inc["id"]) > before_id and inc.get("ticket")
        ]
        if len(tickets) != 1 or tickets[0] != ticket_key:
            raise RuntimeError(f"Expected 1 deduplicated ticket, found: {tickets}")

        result = {
            "scenario": "fail",
            "service": service,
            "incident_id": escalated_id,
            "ticket_key": ticket_key,
            "tickets_created": len(tickets),
        }
        print(json.dumps(result))
        return result
    finally:
        try:
            _http_json(
                f"{base_url}/api/v1/admin/chaos/{service}/permanent-failure",
                method="POST",
                body={"enabled": False},
                headers=auth,
            )
        except Exception:
            pass
        try:
            _docker_run(["start", container])
        except Exception:
            pass


def main() -> int:
    parser = argparse.ArgumentParser(description="E2E recovery verification script")
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--service", default="web-api", choices=sorted(ALLOWED_SERVICES))
    parser.add_argument("--scenario", default="recover", choices=("recover", "fail"))
    parser.add_argument("--timeout", type=int, default=180)
    parser.add_argument("--admin-token", default="dev-admin-token-change-me")
    args = parser.parse_args()

    try:
        if args.scenario == "recover":
            run_recover(args.base_url.rstrip("/"), args.service, args.timeout)
        else:
            run_fail(args.base_url.rstrip("/"), args.service, args.admin_token, args.timeout)
        return 0
    except (urllib.error.URLError, subprocess.CalledProcessError, RuntimeError, TimeoutError) as e:
        print(f"E2E FAILED: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
