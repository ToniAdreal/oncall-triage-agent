"""Read-only diagnostic checks.

Each check parses a bundled sample log file and returns measured values as
evidence. Checks never change anything: they only read logs, which is what
makes them safe to run automatically before any remediation is proposed.
"""

from __future__ import annotations

import re
from pathlib import Path

from .models import CheckResult

_METRIC_RE = re.compile(r"METRIC\s+(.*)")
_KV_RE = re.compile(r"(\w+)=([0-9]*\.?[0-9]+)")


def _metric_lines(lines: list[str]) -> list[dict[str, float]]:
    out = []
    for line in lines:
        m = _METRIC_RE.search(line)
        if m:
            out.append({k: float(v) for k, v in _KV_RE.findall(m.group(1))})
    return out


def _last_metric(lines: list[str], key: str) -> float | None:
    values = [m[key] for m in _metric_lines(lines) if key in m]
    return values[-1] if values else None


def check_db_pool_saturation(lines: list[str]) -> CheckResult:
    active = _last_metric(lines, "pool_active")
    maximum = _last_metric(lines, "pool_max")
    waiting = _last_metric(lines, "pool_waiting") or 0.0
    if active is None or maximum is None:
        return CheckResult("db_pool_saturation", "unknown", "No pool metrics in log.", {})
    ratio = active / maximum if maximum else 0.0
    status = "critical" if ratio >= 0.95 or waiting > 0 else "warn" if ratio >= 0.8 else "ok"
    return CheckResult(
        "db_pool_saturation",
        status,
        f"Connection pool at {active:.0f}/{maximum:.0f} ({ratio:.0%}), {waiting:.0f} threads waiting.",
        {"pool_active": active, "pool_max": maximum, "pool_waiting": waiting, "saturation_ratio": round(ratio, 3)},
    )


def check_db_long_queries(lines: list[str]) -> CheckResult:
    durations = [float(d) for d in re.findall(r"long_query duration_ms=([0-9]+)", "\n".join(lines))]
    if not durations:
        return CheckResult("db_long_queries", "ok", "No long-running queries observed.", {"long_query_count": 0})
    worst = max(durations)
    status = "critical" if worst >= 60_000 else "warn"
    return CheckResult(
        "db_long_queries",
        status,
        f"{len(durations)} long-running queries observed; worst duration {worst:.0f} ms.",
        {"long_query_count": len(durations), "worst_duration_ms": worst},
    )


def check_db_replication_lag(lines: list[str]) -> CheckResult:
    lag = _last_metric(lines, "replica_lag_seconds")
    if lag is None:
        return CheckResult("db_replication_lag", "unknown", "No replication lag metric in log.", {})
    status = "critical" if lag >= 240 else "warn" if lag >= 60 else "ok"
    return CheckResult(
        "db_replication_lag", status, f"Replica lag is {lag:.0f} seconds.", {"replica_lag_seconds": lag}
    )


def check_cache_memory_pressure(lines: list[str]) -> CheckResult:
    used = _last_metric(lines, "used_memory_bytes")
    maximum = _last_metric(lines, "maxmemory_bytes")
    if used is None or maximum is None:
        return CheckResult("cache_memory_pressure", "unknown", "No cache memory metrics in log.", {})
    ratio = used / maximum if maximum else 0.0
    status = "critical" if ratio >= 0.95 else "warn" if ratio >= 0.85 else "ok"
    return CheckResult(
        "cache_memory_pressure",
        status,
        f"Cache memory at {used / 1e9:.2f} GB of {maximum / 1e9:.2f} GB ({ratio:.0%}).",
        {"used_memory_bytes": used, "maxmemory_bytes": maximum, "memory_ratio": round(ratio, 3)},
    )


def check_cache_eviction_rate(lines: list[str]) -> CheckResult:
    values = [m["evicted_keys"] for m in _metric_lines(lines) if "evicted_keys" in m]
    if not values:
        return CheckResult("cache_eviction_rate", "unknown", "No eviction counter in log.", {})
    delta = values[-1] - values[0]
    status = "critical" if delta >= 10_000 else "warn" if delta >= 1_000 else "ok"
    return CheckResult(
        "cache_eviction_rate",
        status,
        f"evicted_keys rose by {delta:.0f} over the log window (now {values[-1]:.0f}).",
        {"evicted_keys_delta": delta, "evicted_keys_latest": values[-1]},
    )


def check_upstream_latency(lines: list[str]) -> CheckResult:
    pairs = [
        (float(a), float(b))
        for a, b in re.findall(r"own_ms=([0-9]+) upstream_ms=([0-9]+)", "\n".join(lines))
    ]
    if not pairs:
        return CheckResult("upstream_latency", "unknown", "No upstream latency samples in log.", {})
    worst_upstream = max(u for _, u in pairs)
    worst_own = max(o for o, _ in pairs)
    status = "critical" if worst_upstream >= 3_000 else "warn" if worst_upstream >= 1_000 else "ok"
    return CheckResult(
        "upstream_latency",
        status,
        f"Worst upstream call {worst_upstream:.0f} ms vs worst own processing {worst_own:.0f} ms.",
        {"worst_upstream_ms": worst_upstream, "worst_own_ms": worst_own, "samples": len(pairs)},
    )


def check_error_rate(lines: list[str]) -> CheckResult:
    totals = [(m.get("requests_total"), m.get("requests_error")) for m in _metric_lines(lines)]
    totals = [(t, e) for t, e in totals if t is not None and e is not None]
    if totals:
        total, errors = totals[-1]
        rate = errors / total if total else 0.0
        status = "critical" if rate >= 0.05 else "warn" if rate >= 0.01 else "ok"
        return CheckResult(
            "error_rate", status, f"Error rate {rate:.2%} ({errors:.0f} of {total:.0f} requests).",
            {"error_rate": round(rate, 4), "requests_total": total, "requests_error": errors},
        )
    errors = sum(1 for line in lines if " ERROR " in line)
    total = len(lines)
    rate = errors / total if total else 0.0
    status = "critical" if rate >= 0.25 else "warn" if rate >= 0.1 else "ok"
    return CheckResult(
        "error_rate", status, f"{errors} ERROR lines out of {total} log lines ({rate:.0%}).",
        {"error_lines": errors, "total_lines": total, "error_line_ratio": round(rate, 3)},
    )


def check_disk_usage(lines: list[str]) -> CheckResult:
    pct = _last_metric(lines, "disk_used_pct")
    if pct is None:
        return CheckResult("disk_usage", "unknown", "No disk usage metric in log.", {})
    status = "critical" if pct >= 90 else "warn" if pct >= 80 else "ok"
    return CheckResult("disk_usage", status, f"Disk usage at {pct:.0f} percent.", {"disk_used_pct": pct})


def check_queue_backlog(lines: list[str]) -> CheckResult:
    depth = _last_metric(lines, "backlog_depth")
    if depth is None:
        return CheckResult("queue_backlog", "unknown", "No backlog metric in log.", {})
    status = "critical" if depth >= 5_000 else "warn" if depth >= 1_000 else "ok"
    return CheckResult(
        "queue_backlog", status, f"Queue backlog depth is {depth:.0f} messages.", {"backlog_depth": depth}
    )


def check_index_freshness(lines: list[str]) -> CheckResult:
    age = _last_metric(lines, "index_age_minutes")
    if age is None:
        return CheckResult("index_freshness", "unknown", "No index freshness metric in log.", {})
    status = "critical" if age >= 30 else "warn" if age >= 10 else "ok"
    return CheckResult(
        "index_freshness", status, f"Newest indexed document is {age:.0f} minutes old.", {"index_age_minutes": age}
    )


CHECKS = {
    "db_pool_saturation": check_db_pool_saturation,
    "db_long_queries": check_db_long_queries,
    "db_replication_lag": check_db_replication_lag,
    "cache_memory_pressure": check_cache_memory_pressure,
    "cache_eviction_rate": check_cache_eviction_rate,
    "upstream_latency": check_upstream_latency,
    "error_rate": check_error_rate,
    "disk_usage": check_disk_usage,
    "queue_backlog": check_queue_backlog,
    "index_freshness": check_index_freshness,
}


def run_checks(check_names: list[str], log_path: Path | None) -> list[CheckResult]:
    """Run the named read-only checks against one sample log file."""
    if log_path is None or not log_path.exists():
        return [
            CheckResult(name, "unknown", "No log file available for this check.", {})
            for name in check_names
        ]
    lines = log_path.read_text(encoding="utf-8").splitlines()
    results = []
    for name in check_names:
        fn = CHECKS.get(name)
        if fn is None:
            results.append(CheckResult(name, "unknown", "Check not implemented.", {}))
        else:
            results.append(fn(lines))
    return results
