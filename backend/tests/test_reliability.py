"""Reliability guarantees for the public interception path.

The gateway promises zero-pause behavior: a database problem must not freeze
an agent whose decision was already computed. These tests pin the fail-open
default, the opt-in strict mode, the absence of internal details in error
responses, and the rate limiter.
"""

import asyncio
import os

import pytest
from fastapi import HTTPException

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("GATEWAY_API_KEY", "test-admin-key")

from app.api.v1.endpoints import intercept as intercept_endpoint  # noqa: E402
from app.core.config import Settings, settings  # noqa: E402
from app.core.rate_limit import SlidingWindowRateLimiter, enforce_rate_limit  # noqa: E402
from app.schemas.agent import AgentActionPayload  # noqa: E402


class FakeSession:
    """Session stand-in that can simulate a failing audit write."""

    def __init__(self, fail_commit: bool = False, fail_exec: bool = False):
        self.added = []
        self.committed = False
        self.rolled_back = False
        self.fail_commit = fail_commit
        self.fail_exec = fail_exec

    def add(self, record):
        self.added.append(record)

    def commit(self):
        if self.fail_commit:
            raise RuntimeError("connection reset by peer (password=super-secret)")
        self.committed = True

    def refresh(self, record):
        return None

    def rollback(self):
        self.rolled_back = True

    def exec(self, statement):
        if self.fail_exec:
            raise RuntimeError("connection to server failed")
        raise AssertionError("not expected in these tests")


class FakeClient:
    host = "203.0.113.10"


class FakeRequest:
    client = FakeClient()


def _payload():
    return AgentActionPayload(
        workflow_id="wf-reliability",
        proposed_action="issue_refund",
        parameters={"order_id": "ORD-9", "amount": 9000},
    )


def test_audit_failure_does_not_pause_the_agent(monkeypatch):
    monkeypatch.setattr(settings, "REQUIRE_API_KEY", False)
    monkeypatch.setattr(settings, "AUDIT_FAIL_CLOSED", False)
    session = FakeSession(fail_commit=True)

    response = asyncio.run(
        intercept_endpoint.intercept_agent_action(
            payload=_payload(), db=session, x_api_key=None
        )
    )

    assert response.status == "sanitized_and_continued"
    assert response.sanitized_parameters["amount"] == 5000.0
    assert session.committed is False
    assert session.rolled_back is True


def test_audit_failure_is_closed_when_strict_mode_is_enabled(monkeypatch):
    monkeypatch.setattr(settings, "REQUIRE_API_KEY", False)
    monkeypatch.setattr(settings, "AUDIT_FAIL_CLOSED", True)

    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            intercept_endpoint.intercept_agent_action(
                payload=_payload(), db=FakeSession(fail_commit=True), x_api_key=None
            )
        )

    assert exc.value.status_code == 503
    assert "super-secret" not in str(exc.value.detail)


def test_unexpected_errors_do_not_leak_internals(monkeypatch):
    monkeypatch.setattr(settings, "REQUIRE_API_KEY", False)

    def explode(**_kwargs):
        raise RuntimeError("password=super-secret host=db.internal")

    monkeypatch.setattr(intercept_endpoint.rule_engine, "evaluate", explode)

    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            intercept_endpoint.intercept_agent_action(
                payload=_payload(), db=FakeSession(), x_api_key=None
            )
        )

    assert exc.value.status_code == 500
    assert exc.value.detail == "Guardians Gateway encountered an internal error."


def test_audit_log_read_reports_outage_instead_of_empty_list():
    with pytest.raises(HTTPException) as exc:
        asyncio.run(
            intercept_endpoint.get_audit_logs(db=FakeSession(fail_exec=True))
        )

    assert exc.value.status_code == 503


def test_rate_limiter_tracks_identities_and_expires_entries():
    limiter = SlidingWindowRateLimiter(limit_per_minute=2)

    assert limiter.hit("agent-a", now=100.0) is None
    assert limiter.hit("agent-a", now=101.0) is None
    assert limiter.hit("agent-a", now=102.0) == 58
    # A different caller is unaffected.
    assert limiter.hit("agent-b", now=102.0) is None
    # The window has rolled past the first two requests.
    assert limiter.hit("agent-a", now=161.0) is None


def test_rate_limiter_prunes_idle_identities():
    """A public endpoint must not grow the identity map forever."""
    from app.core.rate_limit import MAX_TRACKED_IDENTITIES

    limiter = SlidingWindowRateLimiter(limit_per_minute=5)
    for index in range(MAX_TRACKED_IDENTITIES + 50):
        limiter.hit(f"203.0.113.{index}", now=100.0)

    # A later request sweeps identities whose window has already expired.
    limiter.hit("fresh-caller", now=1000.0)

    assert len(limiter._events) < MAX_TRACKED_IDENTITIES
    assert "fresh-caller" in limiter._events


def test_rate_limit_dependency_returns_429_with_retry_after(monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_PER_MINUTE", 1)
    from app.core import rate_limit

    rate_limit.limiter.reset()

    assert enforce_rate_limit(FakeRequest(), x_api_key="gkey_live_rate") is None
    with pytest.raises(HTTPException) as exc:
        enforce_rate_limit(FakeRequest(), x_api_key="gkey_live_rate")

    assert exc.value.status_code == 429
    assert int(exc.value.headers["Retry-After"]) >= 1


def test_rate_limit_can_be_disabled(monkeypatch):
    monkeypatch.setattr(settings, "RATE_LIMIT_PER_MINUTE", 0)
    from app.core import rate_limit

    rate_limit.limiter.reset()

    for _ in range(5):
        assert enforce_rate_limit(FakeRequest(), x_api_key="gkey_live_off") is None


def test_database_limiter_shares_the_window_across_instances():
    """Two replicas must not each grant the full per-minute budget."""
    from app.core.rate_limit import DatabaseRateLimiter
    from sqlalchemy import create_engine
    from sqlalchemy.pool import StaticPool
    from sqlmodel import SQLModel

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)

    replica_a = DatabaseRateLimiter(2, engine_=engine, clock=lambda: 100.0)
    replica_b = DatabaseRateLimiter(2, engine_=engine, clock=lambda: 100.0)

    assert replica_a.hit("agent-shared") is None
    assert replica_b.hit("agent-shared") is None
    assert replica_a.hit("agent-shared") == 20
    # A different caller keeps its own counter.
    assert replica_b.hit("agent-other") is None


def test_database_limiter_falls_back_when_the_store_is_unavailable():
    from app.core.rate_limit import DatabaseRateLimiter
    from sqlalchemy import create_engine

    broken = create_engine("sqlite://")  # table never created
    limiter = DatabaseRateLimiter(1, engine_=broken, clock=lambda: 100.0)

    assert limiter.hit("agent-fallback") is None
    assert limiter.hit("agent-fallback") is not None


def test_edge_backend_skips_local_enforcement():
    from app.core import rate_limit

    original = settings.RATE_LIMIT_BACKEND
    try:
        settings.RATE_LIMIT_BACKEND = "edge"
        assert rate_limit._active_limiter() is None
    finally:
        settings.RATE_LIMIT_BACKEND = original


def test_production_requires_key_enforcement():
    with pytest.raises(ValueError, match="REQUIRE_API_KEY"):
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            DATABASE_URL="postgresql+psycopg://user:pass@host:5432/db",
            GATEWAY_API_KEY="a" * 32,
            REQUIRE_API_KEY=False,
            RATE_LIMIT_BACKEND="database",
        )


def test_production_rejects_placeholder_admin_key():
    with pytest.raises(ValueError, match="GATEWAY_API_KEY"):
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            DATABASE_URL="postgresql+psycopg://user:pass@host:5432/db",
            GATEWAY_API_KEY="replace-with-a-long-random-string",
            REQUIRE_API_KEY=True,
            RATE_LIMIT_BACKEND="database",
        )


def test_production_settings_accept_a_real_key():
    parsed = Settings(
        _env_file=None,
        ENVIRONMENT="production",
        DATABASE_URL="postgresql+psycopg://user:pass@host:5432/db",
        GATEWAY_API_KEY="b" * 32,
        REQUIRE_API_KEY=True,
        RATE_LIMIT_BACKEND="database",
    )

    assert parsed.REQUIRE_API_KEY is True


def test_production_rejects_the_in_process_limiter():
    with pytest.raises(ValueError, match="RATE_LIMIT_BACKEND"):
        Settings(
            _env_file=None,
            ENVIRONMENT="production",
            DATABASE_URL="postgresql+psycopg://user:pass@host:5432/db",
            GATEWAY_API_KEY="c" * 32,
            REQUIRE_API_KEY=True,
            RATE_LIMIT_BACKEND="memory",
        )


def test_unknown_rate_limit_backend_is_rejected():
    with pytest.raises(ValueError, match="RATE_LIMIT_BACKEND"):
        Settings(
            _env_file=None,
            DATABASE_URL="sqlite://",
            GATEWAY_API_KEY="test-admin-key",
            RATE_LIMIT_BACKEND="redis",
        )
