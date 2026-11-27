"""The scrape endpoint must emit valid, label-escaped Prometheus text."""

import os

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("GATEWAY_API_KEY", "test-admin-key")

from app.core import metrics  # noqa: E402


def test_registry_renders_counters_and_latency_totals():
    metrics.reset()
    try:
        metrics.record_interception("sanitized_and_continued", "critical", 0.5)
        metrics.record_interception("auto_approved", "standard", 1.5)
        metrics.record_audit_write_failure()
        metrics.record_rate_limit()
        metrics.record_forward()

        text = metrics.render()

        assert (
            'guardians_intercept_total{status="sanitized_and_continued",risk_level="critical"} 1'
            in text
        )
        assert 'guardians_intercept_total{status="auto_approved",risk_level="standard"} 1' in text
        assert "guardians_engine_latency_ms_count 2" in text
        assert "guardians_engine_latency_ms_sum 2.000000" in text
        assert "guardians_audit_write_failures_total 1" in text
        assert "guardians_rate_limited_total 1" in text
        assert "guardians_forwarded_total 1" in text
        assert text.endswith("\n")
    finally:
        metrics.reset()


def test_label_values_are_escaped():
    metrics.reset()
    try:
        metrics.record_interception('weird"value\\', "high", 0.1)
        text = metrics.render()

        assert 'status="weird\\"value\\\\"' in text
    finally:
        metrics.reset()
