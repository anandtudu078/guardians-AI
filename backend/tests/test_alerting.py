"""The settings webhook used to be a stored string nobody sent anything to.

Alerting is best-effort by design: a dead webhook must never fail an agent's
request, and the alert body must not carry the intercepted payload.
"""

import os

import pytest
import requests

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("GATEWAY_API_KEY", "test-admin-key")

from app.services import alerting  # noqa: E402


def test_only_high_and_critical_outcomes_alert():
    assert alerting.should_alert("critical") is True
    assert alerting.should_alert("HIGH") is True
    assert alerting.should_alert("standard") is False


def test_alert_body_omits_the_intercepted_parameters():
    body = alerting.build_payload(
        workflow_id="wf-1",
        action="issue_refund",
        risk_level="critical",
        reason="Amount capped",
        api_key_id="key_abc",
    )

    assert "wf-1" in body["text"]
    assert body["action"] == "issue_refund"
    assert "parameters" not in body
    assert "sanitized_parameters" not in body


def test_delivery_is_skipped_without_a_webhook_url():
    assert alerting.deliver(None, {"text": "hi"}) is False
    assert alerting.deliver("", {"text": "hi"}) is False


def test_delivery_succeeds_on_2xx(monkeypatch):
    calls = []

    class Response:
        status_code = 204

    def fake_post(url, json=None, timeout=None):
        calls.append((url, json, timeout))
        return Response()

    monkeypatch.setattr(alerting.requests, "post", fake_post)

    assert alerting.deliver("https://hooks.example.com/x", {"text": "hi"}) is True
    assert calls[0][0] == "https://hooks.example.com/x"


def test_delivery_swallows_transport_failures(monkeypatch):
    def explode(*_args, **_kwargs):
        raise requests.ConnectionError("host unreachable")

    monkeypatch.setattr(alerting.requests, "post", explode)

    # A failing webhook must not raise into the interception path.
    assert alerting.deliver("https://hooks.example.com/x", {"text": "hi"}) is False


def test_delivery_reports_error_statuses_without_raising(monkeypatch):
    class Response:
        status_code = 500

    monkeypatch.setattr(alerting.requests, "post", lambda *a, **k: Response())

    assert alerting.deliver("https://hooks.example.com/x", {"text": "hi"}) is False


@pytest.mark.parametrize("risk", ["critical", "high"])
def test_matching_risk_levels_are_alerted(risk):
    assert alerting.should_alert(risk)
