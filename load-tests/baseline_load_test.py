"""
PayPilot Baseline / Load Test
Simulates 100 concurrent virtual users running continuously for 60 seconds.

Outputs:
  - Console summary (RPS, Min/Avg/P95/Max response times, per-endpoint breakdown)
  - load-tests/baseline-load-report.md
  - load-tests/baseline-load-results.json

Usage:
  .venv/Scripts/python.exe load-tests/baseline_load_test.py --url http://127.0.0.1:8000 --users 100 --duration 60
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import statistics
import time
from collections import defaultdict
from datetime import datetime

import httpx


def percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = int(round((pct / 100.0) * (len(sorted_vals) - 1)))
    return sorted_vals[max(0, min(idx, len(sorted_vals) - 1))]


async def wait_for_server(client: httpx.AsyncClient, base_url: str, timeout_s: float = 20.0) -> None:
    deadline = time.perf_counter() + timeout_s
    while time.perf_counter() < deadline:
        try:
            r = await client.get(f"{base_url}/health")
            if r.status_code == 200:
                return
        except Exception:
            pass
        await asyncio.sleep(0.5)
    raise RuntimeError(f"Server at {base_url} did not become ready within {timeout_s}s")


async def setup_test_user(client: httpx.AsyncClient, base_url: str) -> str:
    email = f"loadtest_{int(time.time())}@paypilot.in"
    password = "LoadTestPassword@123"
    reg = await client.post(
        f"{base_url}/register",
        json={
            "name": "Load Test User",
            "email": email,
            "phone": "+919876543210",
            "password": password,
        },
    )
    if reg.status_code in (200, 201):
        return reg.json()["access_token"]

    login = await client.post(
        f"{base_url}/login",
        json={"email": email, "password": password},
    )
    login.raise_for_status()
    return login.json()["access_token"]


async def virtual_user(
    user_idx: int,
    client: httpx.AsyncClient,
    base_url: str,
    headers: dict[str, str],
    end_time: float,
    records: list[tuple[str, int, float]],
) -> None:
    endpoints = [
        ("GET /health", "/health", False),
        ("GET /dashboard", "/dashboard", True),
        ("GET /transactions", "/transactions", True),
        ("GET /prediction", "/prediction", True),
        ("GET /savings-tips", "/savings-tips", True),
        ("GET /api/profile/finance", "/api/profile/finance", True),
        ("GET /api/categories", "/api/categories", True),
        ("GET /statements/summary", "/statements/summary", True),
    ]
    step = user_idx % len(endpoints)
    while time.perf_counter() < end_time:
        label, path, needs_auth = endpoints[step % len(endpoints)]
        step += 1
        t0 = time.perf_counter()
        status_code = 0
        try:
            resp = await client.get(
                f"{base_url}{path}",
                headers=headers if needs_auth else None,
            )
            status_code = resp.status_code
        except Exception:
            status_code = 0
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        records.append((label, status_code, elapsed_ms))
        await asyncio.sleep(0.05)


async def run_load_test(base_url: str, users: int, duration: int) -> dict:
    limits = httpx.Limits(max_connections=users + 20, max_keepalive_connections=users + 20)
    timeout = httpx.Timeout(15.0)
    records: list[tuple[str, int, float]] = []

    async with httpx.AsyncClient(limits=limits, timeout=timeout) as client:
        await wait_for_server(client, base_url)
        token = await setup_test_user(client, base_url)
        headers = {"Authorization": f"Bearer {token}"}

        start = time.perf_counter()
        end_time = start + duration
        tasks = [
            asyncio.create_task(virtual_user(i, client, base_url, headers, end_time, records))
            for i in range(users)
        ]
        await asyncio.gather(*tasks)
        actual_duration = time.perf_counter() - start

    latencies = sorted(r[2] for r in records)
    total_reqs = len(records)
    success_reqs = sum(1 for _, code, _ in records if 200 <= code < 300)
    failed_reqs = total_reqs - success_reqs
    rps = total_reqs / actual_duration if actual_duration > 0 else 0.0

    per_ep: dict[str, dict] = {}
    grouped: dict[str, list[tuple[int, float]]] = defaultdict(list)
    for label, code, ms in records:
        grouped[label].append((code, ms))

    for label, items in sorted(grouped.items()):
        lats = sorted(ms for _, ms in items)
        ok = sum(1 for code, _ in items if 200 <= code < 300)
        per_ep[label] = {
            "count": len(items),
            "success": ok,
            "failed": len(items) - ok,
            "min_ms": round(lats[0], 2),
            "avg_ms": round(statistics.mean(lats), 2),
            "p95_ms": round(percentile(lats, 95), 2),
            "max_ms": round(lats[-1], 2),
        }

    return {
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "base_url": base_url,
        "virtual_users": users,
        "duration_seconds": round(actual_duration, 2),
        "total_requests": total_reqs,
        "successful_requests": success_reqs,
        "failed_requests": failed_reqs,
        "error_rate_pct": round((failed_reqs / total_reqs) * 100, 2) if total_reqs else 0.0,
        "rps": round(rps, 2),
        "response_time_ms": {
            "min": round(latencies[0], 2) if latencies else 0.0,
            "avg": round(statistics.mean(latencies), 2) if latencies else 0.0,
            "p95": round(percentile(latencies, 95), 2) if latencies else 0.0,
            "max": round(latencies[-1], 2) if latencies else 0.0,
        },
        "endpoints": per_ep,
    }


def write_reports(summary: dict) -> None:
    out_dir = os.path.dirname(os.path.abspath(__file__))
    json_path = os.path.join(out_dir, "baseline-load-results.json")
    md_path = os.path.join(out_dir, "baseline-load-report.md")

    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    rt = summary["response_time_ms"]
    lines = [
        "# PayPilot Baseline / Load Test Report",
        "",
        f"- **Executed At:** {summary['timestamp']}",
        f"- **Target URL:** `{summary['base_url']}`",
        f"- **Virtual Users:** {summary['virtual_users']}",
        f"- **Duration:** {summary['duration_seconds']}s",
        "",
        "## Overall Metrics",
        "",
        f"- **Total Requests:** {summary['total_requests']}",
        f"- **Successful (2xx):** {summary['successful_requests']}",
        f"- **Failed:** {summary['failed_requests']} ({summary['error_rate_pct']}%)",
        f"- **Requests per Second (RPS):** **{summary['rps']} req/sec**",
        f"- **Response Time — Min:** {rt['min']} ms",
        f"- **Response Time — Average:** {rt['avg']} ms",
        f"- **Response Time — P95:** {rt['p95']} ms",
        f"- **Response Time — Max:** {rt['max']} ms",
        "",
        "## Per-Endpoint Breakdown",
        "",
        "| Endpoint | Requests | Success | Failed | Min (ms) | Avg (ms) | P95 (ms) | Max (ms) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for ep, m in summary["endpoints"].items():
        lines.append(
            f"| `{ep}` | {m['count']} | {m['success']} | {m['failed']} | "
            f"{m['min_ms']} | {m['avg_ms']} | {m['p95_ms']} | {m['max_ms']} |"
        )
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--users", type=int, default=100)
    parser.add_argument("--duration", type=int, default=60)
    args = parser.parse_args()

    summary = asyncio.run(run_load_test(args.url.rstrip("/"), args.users, args.duration))
    write_reports(summary)

    rt = summary["response_time_ms"]
    print(f"=== Baseline Load Test Complete ===")
    print(f"Virtual Users : {summary['virtual_users']}")
    print(f"Duration      : {summary['duration_seconds']}s")
    print(f"Total Requests: {summary['total_requests']} (Success: {summary['successful_requests']}, Failed: {summary['failed_requests']})")
    print(f"Throughput    : {summary['rps']} req/sec")
    print(f"Response Time : Min={rt['min']}ms | Avg={rt['avg']}ms | P95={rt['p95']}ms | Max={rt['max']}ms")


if __name__ == "__main__":
    main()
