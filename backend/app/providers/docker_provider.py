"""DockerProvider executing real container restarts and safe demo-volume rotation."""

from __future__ import annotations

import logging
import shutil
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import docker
import httpx
from docker.errors import DockerException, NotFound

from app.core.config import ServiceTarget, Settings
from app.core.errors import NotAllowedError, UnknownServiceError
from app.providers.base import ActionResult, HealthResult, RemediationProvider
from app.schemas.api import MetricsPoint, MetricsSeriesOut, MetricsSummaryOut, ServiceOut

logger = logging.getLogger(__name__)

SENTINEL_FILENAME = ".selfheal-demo-volume"
MAX_DEMO_VOLUME_BYTES = 512 * 1024 * 1024  # 512 MB safety ceiling
LOG_TAIL_KEEP_LINES = 200
FILLER_CHUNK_BYTES = 4 * 1024 * 1024  # 4 MB


def _validate_demo_volume(log_dir: Path) -> Path:
    """Ensure log rotation/fill only ever touches a small dedicated demo volume."""
    resolved = log_dir.resolve()
    if resolved == Path(resolved.anchor):
        raise NotAllowedError("Refusing to operate on filesystem root.")
    if not resolved.exists() or not resolved.is_dir():
        raise NotAllowedError(f"Demo log directory '{resolved}' does not exist.")
    sentinel = resolved / SENTINEL_FILENAME
    if not sentinel.exists() or sentinel.is_symlink():
        raise NotAllowedError(
            f"Safety sentinel '{SENTINEL_FILENAME}' missing in demo log directory."
        )
    usage = shutil.disk_usage(resolved)
    if usage.total >= MAX_DEMO_VOLUME_BYTES:
        raise NotAllowedError(
            f"Refusing demo volume operation: volume size {usage.total} bytes "
            f"exceeds {MAX_DEMO_VOLUME_BYTES} bytes safety limit."
        )
    return resolved


class DockerProvider(RemediationProvider):
    """Real remediation provider backed by docker-socket-proxy and Prometheus."""

    name = "docker"
    simulated = False

    def __init__(
        self,
        settings: Settings,
        docker_client: Any | None = None,
        http_client: httpx.Client | None = None,
    ) -> None:
        self._settings = settings
        self._services: dict[str, ServiceTarget] = settings.service_map
        self._allowlist: frozenset[str] = settings.allowed_container_set
        self._docker_client = docker_client
        self._http = http_client or httpx.Client(timeout=httpx.Timeout(3.0))

    def _client(self) -> Any:
        if self._docker_client is None:
            self._docker_client = docker.DockerClient(
                base_url=self._settings.DOCKER_HOST,
                timeout=10,
            )
        return self._docker_client

    def _require_target(self, service: str) -> ServiceTarget:
        target = self._services.get(service)
        if target is None:
            raise UnknownServiceError(service)
        if target.container_name not in self._allowlist:
            raise NotAllowedError(
                f"Container '{target.container_name}' is not in ALLOWED_CONTAINERS."
            )
        return target

    def ping(self) -> bool:
        try:
            return bool(self._client().ping())
        except Exception as exc:
            logger.warning("Docker ping failed: %s", exc)
            return False

    def list_services(self) -> list[ServiceOut]:
        now = datetime.now(tz=UTC)
        results: list[ServiceOut] = []
        for target in self._services.values():
            status = "unknown"
            healthy = False
            detail = "unavailable"
            if target.container_name in self._allowlist:
                try:
                    container = self._client().containers.get(target.container_name)
                    status = str(container.status)
                except NotFound:
                    status = "missing"
                    detail = "container not found"
                except DockerException as exc:
                    status = "unreachable"
                    detail = f"docker error: {exc}"
                else:
                    health = self._http_health(target, status)
                    healthy = health.healthy
                    detail = health.detail
            else:
                detail = "not allowlisted"
            broken_marker = Path(self._settings.CHAOS_DIR) / f"{target.name}.broken"
            results.append(
                ServiceOut(
                    name=target.name,
                    container_name=target.container_name,
                    status=status,
                    healthy=healthy,
                    detail=detail,
                    last_checked=now,
                    simulated=False,
                    permanently_broken=broken_marker.exists(),
                )
            )
        return results

    def _http_health(self, target: ServiceTarget, container_status: str) -> HealthResult:
        if container_status != "running":
            return HealthResult(healthy=False, detail=f"container status is '{container_status}'")
        try:
            resp = self._http.get(target.health_url)
            if resp.status_code == 200:
                return HealthResult(healthy=True, detail="HTTP 200 OK", status_code=200)
            return HealthResult(
                healthy=False,
                detail=f"unexpected HTTP status {resp.status_code}",
                status_code=resp.status_code,
            )
        except httpx.HTTPError as exc:
            return HealthResult(healthy=False, detail=f"health probe failed: {exc}")

    def check_health(self, service: str) -> HealthResult:
        target = self._require_target(service)
        try:
            container = self._client().containers.get(target.container_name)
            container.reload()
            status = str(container.status)
        except NotFound:
            return HealthResult(healthy=False, detail="container not found")
        except DockerException as exc:
            return HealthResult(healthy=False, detail=f"docker error: {exc}")
        return self._http_health(target, status)

    def restart_service(self, service: str) -> ActionResult:
        target = self._require_target(service)
        try:
            container = self._client().containers.get(target.container_name)
            status = str(container.status)
            if status in {"exited", "created", "dead"}:
                container.start()
                verb = "started"
            else:
                container.restart(timeout=10)
                verb = "restarted"
            return ActionResult(
                success=True,
                message=f"Container '{target.container_name}' {verb}.",
                simulated=False,
            )
        except NotFound:
            return ActionResult(
                success=False,
                message=f"Container '{target.container_name}' not found.",
                error="container_not_found",
                simulated=False,
            )
        except DockerException as exc:
            logger.exception("Docker restart failed for %s", target.container_name)
            return ActionResult(
                success=False,
                message=f"Failed to restart '{target.container_name}'.",
                error=str(exc),
                simulated=False,
            )

    def rotate_logs(self, service: str) -> ActionResult:
        self._require_target(service)
        try:
            root = _validate_demo_volume(Path(self._settings.DEMO_LOG_DIR))
        except NotAllowedError as exc:
            return ActionResult(
                success=False,
                message="Log rotation blocked by safety check.",
                error=exc.message,
                simulated=False,
            )

        removed = 0
        truncated = 0
        for entry in list(root.iterdir()):
            if entry.is_symlink():
                continue
            resolved_entry = entry.resolve()
            if root not in resolved_entry.parents:
                continue
            name = entry.name
            if name == SENTINEL_FILENAME or not entry.is_file():
                continue
            if (name.startswith("filler-") and name.endswith(".bin")) or (
                ".log." in name and name.rsplit(".log.", 1)[1].isdigit()
            ):
                entry.unlink(missing_ok=True)
                removed += 1
            elif name.endswith(".log"):
                try:
                    content = entry.read_text(encoding="utf-8", errors="replace").splitlines()
                    tail = content[-LOG_TAIL_KEEP_LINES:]
                    entry.write_text("\n".join(tail) + ("\n" if tail else ""), encoding="utf-8")
                    truncated += 1
                except OSError as exc:
                    return ActionResult(
                        success=False,
                        message=f"Failed truncating log '{name}'.",
                        error=str(exc),
                        simulated=False,
                    )

        return ActionResult(
            success=True,
            message=(
                f"Rotated demo volume: removed {removed} file(s), truncated {truncated} log(s)."
            ),
            simulated=False,
        )

    def fill_demo_volume(self, target_ratio: float = 0.9) -> dict[str, Any]:
        """Write 4 MB filler chunks into the guarded demo volume until target usage."""
        root = _validate_demo_volume(Path(self._settings.DEMO_LOG_DIR))
        written = 0
        idx = int(time.time())
        while True:
            usage = shutil.disk_usage(root)
            ratio = usage.used / usage.total if usage.total else 0.0
            if ratio >= target_ratio or usage.free < FILLER_CHUNK_BYTES:
                break
            filler = root / f"filler-{idx}-{written}.bin"
            with filler.open("wb") as handle:
                handle.write(b"\x00" * FILLER_CHUNK_BYTES)
            written += 1
            if written >= 32:
                break
        final_usage = shutil.disk_usage(root)
        final_ratio = final_usage.used / final_usage.total if final_usage.total else 0.0
        return {"chunks_written": written, "usage_percent": round(final_ratio * 100, 1)}

    def get_logs(self, service: str, lines: int = 100) -> str:
        target = self._require_target(service)
        safe_lines = max(1, min(lines, 500))
        try:
            container = self._client().containers.get(target.container_name)
            raw = container.logs(tail=safe_lines, stdout=True, stderr=True)
            if isinstance(raw, bytes):
                return raw.decode("utf-8", errors="replace")
            return str(raw)
        except DockerException as exc:
            logger.warning("Failed to fetch logs for %s: %s", target.container_name, exc)
            return f"[error reading container logs: {exc}]"

    def _prom_instant(self, query: str) -> float | None:
        url = f"{self._settings.PROMETHEUS_URL.rstrip('/')}/api/v1/query"
        try:
            resp = self._http.get(url, params={"query": query})
            resp.raise_for_status()
            data = resp.json()
            results = data.get("data", {}).get("result", [])
            if not results:
                return None
            return round(float(results[0]["value"][1]), 2)
        except (httpx.HTTPError, ValueError, KeyError, IndexError):
            return None

    def _prom_range(self, query: str, minutes: int) -> list[tuple[int, float]]:
        now = int(time.time())
        start = now - minutes * 60
        step = max(5, (minutes * 60) // 60)
        url = f"{self._settings.PROMETHEUS_URL.rstrip('/')}/api/v1/query_range"
        try:
            resp = self._http.get(
                url,
                params={"query": query, "start": start, "end": now, "step": f"{step}s"},
            )
            resp.raise_for_status()
            data = resp.json()
            results = data.get("data", {}).get("result", [])
            if not results:
                return []
            return [(int(float(ts)), round(float(val), 2)) for ts, val in results[0]["values"]]
        except (httpx.HTTPError, ValueError, KeyError, IndexError):
            return []

    def metrics_summary(self) -> MetricsSummaryOut:
        cpu = self._prom_instant('100 - (avg(rate(node_cpu_seconds_total{mode="idle"}[1m])) * 100)')
        mem = self._prom_instant(
            "(1 - (node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)) * 100"
        )
        disk = self._prom_instant(
            '(1 - (node_filesystem_avail_bytes{mountpoint="/"} '
            '/ node_filesystem_size_bytes{mountpoint="/"})) * 100'
        )
        demo_vol = self._prom_instant("max(demo_volume_usage_ratio) * 100")
        services = self.list_services()
        up_count = sum(1 for svc in services if svc.healthy)
        return MetricsSummaryOut(
            ts=datetime.now(tz=UTC),
            cpu_percent=cpu,
            memory_percent=mem,
            disk_percent=disk,
            demo_volume_percent=demo_vol,
            services_up=up_count,
            services_total=len(services),
            simulated=False,
        )

    def metrics_series(self, minutes: int = 30) -> MetricsSeriesOut:
        cpu_pts = dict(
            self._prom_range(
                '100 - (avg(rate(node_cpu_seconds_total{mode="idle"}[1m])) * 100)',
                minutes,
            )
        )
        mem_pts = dict(
            self._prom_range(
                "(1 - (node_memory_MemAvailable_bytes / node_memory_MemTotal_bytes)) * 100",
                minutes,
            )
        )
        disk_pts = dict(
            self._prom_range(
                '(1 - (node_filesystem_avail_bytes{mountpoint="/"} '
                '/ node_filesystem_size_bytes{mountpoint="/"})) * 100',
                minutes,
            )
        )
        vol_pts = dict(self._prom_range("max(demo_volume_usage_ratio) * 100", minutes))
        all_ts = sorted(set(cpu_pts) | set(mem_pts) | set(disk_pts) | set(vol_pts))
        points = [
            MetricsPoint(
                ts=datetime.fromtimestamp(ts, tz=UTC),
                cpu_percent=cpu_pts.get(ts),
                memory_percent=mem_pts.get(ts),
                disk_percent=disk_pts.get(ts),
                demo_volume_percent=vol_pts.get(ts),
            )
            for ts in all_ts
        ]
        return MetricsSeriesOut(minutes=minutes, points=points, simulated=False)
