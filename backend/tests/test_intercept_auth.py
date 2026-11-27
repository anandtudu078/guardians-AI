"""Regression tests for intercept API-key enforcement.

The gateway used to read REQUIRE_API_KEY with os.getenv even though the value is
loaded from .env by pydantic-settings. Pydantic does not export .env values to
os.environ, so key enforcement silently stayed off. These tests pin the setting
to the Settings object and exercise the endpoint's auth branches directly.
"""

import asyncio
import os

import pytest
from fastapi import HTTPException

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("GATEWAY_API_KEY", "test-admin-key")

from app.api.v1.endpoints import intercept as intercept_endpoint  # noqa: E402
from app.core.config import Settings, settings  # noqa: E402
from app.schemas.agent import AgentActionPayload  # noqa: E402


class FakeSession:
    """Minimal stand-in for the SQLModel session used by the endpoint."""

    def __init__(self):
        self.added = []
        self.committed = False

    def add(self, record):
        self.added.append(record)

    def commit(self):
        self.committed = True

    def refresh(self, record):
        return None

    def rollback(self):
        return None


def _payload():
    return AgentActionPayload(
        workflow_id="wf-test-auth",
        proposed_action="issue_refund",
        parameters={"order_id": "ORD-1", "amount": 9000},
    )


def test_settings_loads_require_api_key_from_env_file(tmp_path):
    env_file = tmp_path / ".env"
    env_file.write_text(
        "DATABASE_URL=sqlite://\n"
        "GATEWAY_API_KEY=test-admin-key\n"
        "REQUIRE_API_KEY=true\n",
        encoding="utf-8",
    )

    parsed = Settings(_env_file=env_file)

    assert parsed.REQUIRE_API_KEY is True


def test_intercept_rejects_missing_key_when_enforcement_is_on(monkeypatch):
    monkeypatch.setattr(settings, "REQUIRE_API_KEY", True)

    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            intercept_endpoint.intercept_agent_action(
                payload=_payload(),
                db=FakeSession(),
                x_api_key=None,
            )
        )

    assert exc.value.status_code == 401


def test_cors_defaults_to_explicit_origins():
    parsed = Settings(_env_file=None)
    origins = [origin.strip() for origin in parsed.CORS_ORIGINS.split(",") if origin.strip()]

    assert origins
    assert "*" not in origins


def test_settings_get_requires_admin_key():
    from app.api.v1 import settings as settings_module
    from app.core.security import require_admin_key

    get_route = next(
        route
        for route in settings_module.router.routes
        if getattr(route, "path", None) == "/v1/settings/"
        and "GET" in getattr(route, "methods", set())
    )

    assert any(
        dependency.call is require_admin_key
        for dependency in get_route.dependant.dependencies
    )


def test_intercept_returns_the_sanitized_payload(monkeypatch):
    monkeypatch.setattr(settings, "REQUIRE_API_KEY", False)
    monkeypatch.setattr(intercept_endpoint.rule_engine, "max_financial_threshold", 5000.0)
    session = FakeSession()

    response = asyncio.run(
        intercept_endpoint.intercept_agent_action(
            payload=_payload(),
            db=session,
            x_api_key=None,
        )
    )

    assert response.status == "sanitized_and_continued"
    assert response.sanitized_parameters["amount"] == 5000.0
    assert response.sanitized_parameters["original_requested_amount"] == 9000.0
    assert session.committed is True
    assert len(session.added) == 1


class FakeVerifiedKey:
    id = "key_abc123"
    name = "agent"
    scopes = ("intercept",)


def test_valid_key_id_is_recorded_on_the_audit_row(monkeypatch):
    """Regression: verify_api_key returned a bool, so the real key ID was lost."""
    monkeypatch.setattr(settings, "REQUIRE_API_KEY", True)
    monkeypatch.setattr(intercept_endpoint, "verify_api_key", lambda _key: FakeVerifiedKey())
    session = FakeSession()

    asyncio.run(
        intercept_endpoint.intercept_agent_action(
            payload=_payload(), db=session, x_api_key="gkey_live_valid"
        )
    )

    assert session.added[0].api_key_id == "key_abc123"


def test_key_without_the_intercept_scope_is_rejected(monkeypatch):
    class AuditOnlyKey(FakeVerifiedKey):
        id = "key_audit_only"
        scopes = ("audit:read",)

    monkeypatch.setattr(settings, "REQUIRE_API_KEY", True)
    monkeypatch.setattr(intercept_endpoint, "verify_api_key", lambda _key: AuditOnlyKey())

    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            intercept_endpoint.intercept_agent_action(
                payload=_payload(), db=FakeSession(), x_api_key="gkey_live_audit"
            )
        )

    assert exc.value.status_code == 403


def test_intercept_rejects_invalid_key_even_when_enforcement_is_off(monkeypatch):
    monkeypatch.setattr(settings, "REQUIRE_API_KEY", False)
    monkeypatch.setattr(intercept_endpoint, "verify_api_key", lambda _key: False)

    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            intercept_endpoint.intercept_agent_action(
                payload=_payload(),
                db=FakeSession(),
                x_api_key="gkey_live_invalid",
            )
        )

    assert exc.value.status_code == 403
