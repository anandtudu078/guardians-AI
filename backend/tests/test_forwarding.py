"""Forward mode turns the gateway from a decision point into an executor.

That is exactly the kind of feature that becomes an SSRF proxy if the
destination is trusted. These tests pin every guard: the feature flag, the host
allowlist, and the plaintext-HTTP restriction.
"""

import asyncio
import os
import threading

import pytest
import requests

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("GATEWAY_API_KEY", "test-admin-key")

from app.api.v1.endpoints import intercept as intercept_endpoint  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.schemas.agent import AgentActionPayload  # noqa: E402
from app.services import forwarding  # noqa: E402


def _enable(monkeypatch, hosts="connector.example.com", enabled=True):
    monkeypatch.setattr(settings, "FORWARD_MODE_ENABLED", enabled)
    monkeypatch.setattr(settings, "FORWARD_ALLOWED_HOSTS", hosts)


def test_disabled_mode_forwards_nothing(monkeypatch):
    _enable(monkeypatch, enabled=False)

    result = forwarding.forward_sanitized_payload(
        "https://connector.example.com/hook", {"a": 1}
    )

    assert result.forwarded is False
    assert result.error == "forward mode disabled"


def test_host_must_be_allowlisted(monkeypatch):
    _enable(monkeypatch, hosts="allowed.example.com")

    refusal = forwarding.validate_target("https://evil.example.com/hook")

    assert refusal is not None
    assert "not in FORWARD_ALLOWED_HOSTS" in refusal


def test_empty_allowlist_refuses_everything(monkeypatch):
    _enable(monkeypatch, hosts="")

    assert forwarding.validate_target("https://allowed.example.com") is not None


def test_plaintext_http_is_refused_for_remote_hosts(monkeypatch):
    _enable(monkeypatch, hosts="connector.example.com")

    refusal = forwarding.validate_target("http://connector.example.com/hook")

    assert refusal is not None
    assert "plaintext" in refusal


def test_loopback_http_is_allowed_for_local_development(monkeypatch):
    _enable(monkeypatch, hosts="127.0.0.1")

    assert forwarding.validate_target("http://127.0.0.1:9000/hook") is None


def test_non_http_schemes_are_refused(monkeypatch):
    _enable(monkeypatch, hosts="connector.example.com")

    assert forwarding.validate_target("file:///etc/passwd") is not None
    assert forwarding.validate_target("gopher://connector.example.com") is not None


def test_missing_url_is_refused(monkeypatch):
    _enable(monkeypatch)

    assert forwarding.validate_target(None) is not None
    assert forwarding.validate_target("") is not None


def test_successful_forward_reports_the_target(monkeypatch):
    _enable(monkeypatch)
    sent = {}

    class Response:
        status_code = 200

    def fake_post(url, json=None, timeout=None):
        sent["url"] = url
        sent["json"] = json
        return Response()

    monkeypatch.setattr(forwarding.requests, "post", fake_post)

    result = forwarding.forward_sanitized_payload(
        "https://connector.example.com/hook", {"amount": 5000}
    )

    assert result.forwarded is True
    assert result.target == "https://connector.example.com/hook"
    assert sent["json"] == {"amount": 5000}


def test_connector_errors_are_reported_not_raised(monkeypatch):
    _enable(monkeypatch)

    def explode(*_args, **_kwargs):
        raise requests.Timeout("connector timed out")

    monkeypatch.setattr(forwarding.requests, "post", explode)

    result = forwarding.forward_sanitized_payload(
        "https://connector.example.com/hook", {"amount": 5000}
    )

    assert result.forwarded is False
    assert "timed out" in result.error


def test_connector_http_errors_are_not_treated_as_success(monkeypatch):
    _enable(monkeypatch)

    class Response:
        status_code = 502

    monkeypatch.setattr(forwarding.requests, "post", lambda *a, **k: Response())

    result = forwarding.forward_sanitized_payload(
        "https://connector.example.com/hook", {"amount": 5000}
    )

    assert result.forwarded is False
    assert result.status_code == 502


def test_forwarding_runs_off_the_event_loop(monkeypatch):
    """A blocking connector call must not run on the event loop thread."""
    monkeypatch.setattr(settings, "FORWARD_MODE_ENABLED", True)
    monkeypatch.setattr(
        intercept_endpoint,
        "_requested_integration",
        lambda _db, _payload: {
            "active": True,
            "forward_url": "https://connector.example.com/hook",
        },
    )
    observed = {}

    def fake_forward(url, payload):
        observed["thread"] = threading.current_thread()
        observed["url"] = url
        observed["payload"] = payload
        return forwarding.ForwardResult(forwarded=True, target=url)

    monkeypatch.setattr(forwarding, "forward_sanitized_payload", fake_forward)

    payload = AgentActionPayload(
        workflow_id="wf-forward",
        proposed_action="issue_refund",
        parameters={"amount": 5000},
    )
    target = asyncio.run(
        intercept_endpoint._forward_if_requested(None, payload, {"amount": 5000})
    )

    assert target == "https://connector.example.com/hook"
    assert observed["thread"] is not threading.main_thread()
    assert observed["payload"]["workflow_id"] == "wf-forward"


def test_production_refuses_forwarding_without_an_allowlist():
    from app.core.config import Settings

    with pytest.raises(ValueError, match="FORWARD_ALLOWED_HOSTS"):
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            DATABASE_URL="postgresql+psycopg://user:pass@host:5432/db",
            GATEWAY_API_KEY="c" * 32,
            REQUIRE_API_KEY=True,
            FORWARD_MODE_ENABLED=True,
            FORWARD_ALLOWED_HOSTS="",
            RATE_LIMIT_BACKEND="database",
        )
