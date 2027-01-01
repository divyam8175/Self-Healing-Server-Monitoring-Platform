"""Measure real recovery times across N runs and write docs/METRICS.md."""

from __future__ import annotations

import argparse
import platform
import statistics
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from e2e_recovery import ALLOWED_SERVICES, run_recover


def _docker_version() -> str:
    try:
        out = subprocess.run(  # noqa: S603, S607
            ["docker", "--version"],
            check=True,
            capture_output=True,
            text=True,
        )
        return out.stdout.strip()
    except Exception:
        return "unknown"


def main() -> int:
    parser = argparse.ArgumentParser(description="Run recovery benchmark and update docs/METRICS.md")
    parser.add_argument("--base-url", default="http://localhost:8000")
    parser.add_argument("--service", default="web-api", choices=sorted(ALLOWED_SERVICES))
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--cooldown-wait", type=int, default=40)
    parser.add_argument("--timeout", type=int, default=180)
    args = parser.parse_args()

    results: list[dict[str, object]] = []
    for idx in range(1, args.runs + 1):
        print(f"=== Run {idx}/{args.runs} ===")
        try:
            res = run_recover(args.base_url.rstrip("/"), args.service, args.timeout)
        except Exception as exc:
            print(f"Benchmark aborted on run {idx}: {exc}", file=sys.stderr)
            return 1
        results.append(res)
        if idx < args.runs:
            print(f"Waiting {args.cooldown_wait}s for cooldown before next run...")
            time.sleep(args.cooldown_wait)

    stop_times = [float(r["stop_to_recovered_s"]) for r in results]
    detect_times = [
        float(r["detect_to_recovered_s"])
        for r in results
        if r.get("detect_to_recovered_s") is not None
    ]

    lines = [
        "# Measured Recovery Metrics",
        "",
        "All numbers below were measured directly by `scripts/measure_recovery.py` against a live",
        "Docker Compose stack. No synthetic or estimated values are included.",
        "",
        f"- **Date (UTC)**: {datetime.now(tz=UTC).isoformat()}",
        f"- **Service**: `{args.service}`",
        f"- **Platform**: {platform.platform()}",
        f"- **Docker**: {_docker_version()}",
        f"- **Runs**: {len(results)}",
        "",
        "## Per-Run Results",
        "",
        "| Run | Incident ID | Stop → Recovered (s) | Alert → Recovered (s) |",
        "| --- | --- | --- | --- |",
    ]
    for i, r in enumerate(results, start=1):
        d_val = r.get("detect_to_recovered_s")
        lines.append(
            f"| {i} | #{r['incident_id']} | {r['stop_to_recovered_s']} | "
            f"{d_val if d_val is not None else '—'} |"
        )

    lines.extend(
        [
            "",
            "## Summary (Stop → Recovered)",
            "",
            f"- **Min**: {min(stop_times):.2f} s",
            f"- **Mean**: {statistics.mean(stop_times):.2f} s",
            f"- **Median**: {statistics.median(stop_times):.2f} s",
            f"- **Max**: {max(stop_times):.2f} s",
        ]
    )
    if detect_times:
        lines.extend(
            [
                "",
                "## Summary (Alert → Recovered)",
                "",
                f"- **Min**: {min(detect_times):.2f} s",
                f"- **Mean**: {statistics.mean(detect_times):.2f} s",
                f"- **Median**: {statistics.median(detect_times):.2f} s",
                f"- **Max**: {max(detect_times):.2f} s",
            ]
        )

    out_path = Path(__file__).resolve().parent.parent / "docs" / "METRICS.md"
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
