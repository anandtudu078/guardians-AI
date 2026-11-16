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
