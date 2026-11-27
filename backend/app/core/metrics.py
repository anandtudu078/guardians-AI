"""Prometheus metrics without pulling in a client library.

The gateway only needs a handful of counters, so a thread-safe in-process
registry plus the text exposition format is enough. Every process exposes its
own numbers, which is what Prometheus expects when it scrapes each replica.
"""

import threading
from collections import Counter
from typing import Dict, Tuple

_lock = threading.Lock()
_interceptions: Counter[Tuple[str, str]] = Counter()
_audit_write_failures = 0
_rate_limited = 0
_forwarded = 0
_latency_sum_ms = 0.0
_latency_count = 0


def record_interception(status: str, risk_level: str, latency_ms: float) -> None:
    global _latency_sum_ms, _latency_count
    with _lock:
        _interceptions[(status, risk_level)] += 1
        _latency_sum_ms += float(latency_ms)
        _latency_count += 1


def record_audit_write_failure() -> None:
    global _audit_write_failures
    with _lock:
        _audit_write_failures += 1


def record_rate_limit() -> None:
    global _rate_limited
    with _lock:
        _rate_limited += 1


def record_forward() -> None:
    global _forwarded
    with _lock:
        _forwarded += 1


def _escape(value: str) -> str:
    return value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n")


def render() -> str:
    """Render the registry in the Prometheus text exposition format."""
    with _lock:
        interceptions: Dict[Tuple[str, str], int] = dict(_interceptions)
        audit_failures = _audit_write_failures
        rate_limited = _rate_limited
        forwarded = _forwarded
        latency_sum = _latency_sum_ms
        latency_count = _latency_count

    lines = [
        "# HELP guardians_intercept_total Interceptions by decision and risk level.",
        "# TYPE guardians_intercept_total counter",
    ]
    for (status, risk_level), count in sorted(interceptions.items()):
        lines.append(
            "guardians_intercept_total"
            f'{{status="{_escape(status)}",risk_level="{_escape(risk_level)}"}} {count}'
        )

    lines.extend(
        [
            "# HELP guardians_audit_write_failures_total Audit rows that could not be persisted.",
            "# TYPE guardians_audit_write_failures_total counter",
            f"guardians_audit_write_failures_total {audit_failures}",
            "# HELP guardians_rate_limited_total Interceptions rejected by the limiter.",
            "# TYPE guardians_rate_limited_total counter",
            f"guardians_rate_limited_total {rate_limited}",
            "# HELP guardians_forwarded_total Sanitized payloads delivered to a connector.",
            "# TYPE guardians_forwarded_total counter",
            f"guardians_forwarded_total {forwarded}",
            "# HELP guardians_engine_latency_ms_sum Total measured rule-engine time.",
            "# TYPE guardians_engine_latency_ms_sum counter",
            f"guardians_engine_latency_ms_sum {latency_sum:.6f}",
            "# HELP guardians_engine_latency_ms_count Number of measured evaluations.",
            "# TYPE guardians_engine_latency_ms_count counter",
            f"guardians_engine_latency_ms_count {latency_count}",
        ]
    )
    return "\n".join(lines) + "\n"


def reset() -> None:
    """Clear the registry; used by tests and after a worker restart."""
    global _audit_write_failures, _rate_limited, _forwarded
    global _latency_sum_ms, _latency_count
    with _lock:
        _interceptions.clear()
        _audit_write_failures = 0
        _rate_limited = 0
        _forwarded = 0
        _latency_sum_ms = 0.0
        _latency_count = 0
