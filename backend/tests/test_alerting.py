"""The settings webhook used to be a stored string nobody sent anything to.

Alerting is best-effort by design: a dead webhook must never fail an agent's
request, and the alert body must not carry the intercepted payload.
"""

import hashlib
import hmac
import json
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

    def fake_post(url, data=None, headers=None, timeout=None):
        calls.append((url, data, headers, timeout))
        return Response()

    monkeypatch.setattr(alerting.requests, "post", fake_post)

    assert alerting.deliver("https://hooks.example.com/x", {"text": "hi"}) is True
    assert calls[0][0] == "https://hooks.example.com/x"
    assert json.loads(calls[0][1]) == {"text": "hi"}


def test_delivery_swallows_transport_failures(monkeypatch):
    def explode(*_args, **_kwargs):
        raise requests.ConnectionError("host unreachable")

    monkeypatch.setattr(alerting.requests, "post", explode)

    # A failing webhook must not raise into the interception path.
    assert alerting.deliver("https://hooks.example.com/x", {"text": "hi"}) is False


def test_delivery_reports_error_statuses_without_raising(monkeypatch):
    class Response:
        status_code = 500

    monkeypatch.setattr(alerting.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(alerting.requests, "post", lambda *a, **k: Response())

    assert alerting.deliver("https://hooks.example.com/x", {"text": "hi"}) is False


def test_transient_failures_are_retried_then_succeed(monkeypatch):
    statuses = [503, 204]
    calls = []

    class Response:
        def __init__(self, status_code):
            self.status_code = status_code

    def fake_post(*_args, **_kwargs):
        calls.append(1)
        return Response(statuses.pop(0))

    monkeypatch.setattr(alerting.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(alerting.requests, "post", fake_post)

    assert alerting.deliver("https://hooks.example.com/x", {"text": "hi"}) is True
    assert len(calls) == 2


def test_client_errors_are_not_retried(monkeypatch):
    calls = []

    class Response:
        status_code = 400

    def fake_post(*_args, **_kwargs):
        calls.append(1)
        return Response()

    monkeypatch.setattr(alerting.requests, "post", fake_post)

    assert alerting.deliver("https://hooks.example.com/x", {"text": "hi"}) is False
    assert len(calls) == 1


def test_signed_delivery_carries_a_verifiable_hmac(monkeypatch):
    captured = {}

    class Response:
        status_code = 204

    def fake_post(url, data=None, headers=None, timeout=None):
        captured["data"] = data
        captured["headers"] = headers
        return Response()

    monkeypatch.setattr(alerting.requests, "post", fake_post)

    assert (
        alerting.deliver(
            "https://hooks.example.com/x", {"text": "hi"}, secret="s3cret"
        )
        is True
    )

    timestamp = captured["headers"][alerting.TIMESTAMP_HEADER]
    expected = hmac.new(
        b"s3cret", timestamp.encode() + b"." + captured["data"], hashlib.sha256
    ).hexdigest()

    assert captured["headers"][alerting.SIGNATURE_HEADER] == f"sha256={expected}"


def test_unsigned_delivery_omits_the_signature(monkeypatch):
    captured = {}

    class Response:
        status_code = 204

    def fake_post(url, data=None, headers=None, timeout=None):
        captured["headers"] = headers
        return Response()

    monkeypatch.setattr(alerting.requests, "post", fake_post)

    alerting.deliver("https://hooks.example.com/x", {"text": "hi"}, secret="")

    assert alerting.SIGNATURE_HEADER not in captured["headers"]


@pytest.mark.parametrize("risk", ["critical", "high"])
def test_matching_risk_levels_are_alerted(risk):
    assert alerting.should_alert(risk)
