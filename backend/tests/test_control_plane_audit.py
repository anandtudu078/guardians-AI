"""Operator actions must leave an audit trail.

An incident review needs both halves: what the agent did (action_audit_logs) and
what a human changed (control_plane_audit_logs). These tests pin the writer, the
mutation hooks, and the failure behaviour.
"""

import asyncio
import os

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("GATEWAY_API_KEY", "test-admin-key")

from app.api.v1 import api_keys, policies  # noqa: E402
from app.models.db_models import ControlPlaneAudit  # noqa: E402
from app.services import audit, config_store  # noqa: E402


@pytest.fixture()
def session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as db:
        config_store.seed_defaults(db)
        yield db


def _entries(session):
    return session.exec(select(ControlPlaneAudit)).all()


def test_record_appends_an_entry(session):
    audit.record(
        session,
        "policy.update",
        detail={"prompt_injection_guard": False},
    )

    entries = _entries(session)
    assert len(entries) == 1
    assert entries[0].action == "policy.update"
    assert entries[0].detail["prompt_injection_guard"] is False
    assert entries[0].actor == "admin"


def test_list_entries_returns_newest_first(session):
    from datetime import datetime, timedelta, timezone

    now = datetime.now(timezone.utc)
    session.add_all(
        [
            ControlPlaneAudit(action="settings.update", created_at=now - timedelta(minutes=5)),
            ControlPlaneAudit(action="key.create", created_at=now),
        ]
    )
    session.commit()

    entries = audit.list_entries(session, limit=10)

    assert [entry.action for entry in entries] == ["key.create", "settings.update"]


def test_key_creation_and_revocation_are_recorded(session):
    created = asyncio.run(
        api_keys.create_api_key(api_keys.CreateKeyRequest(name="agent"), db=session)
    )

    entries = _entries(session)
    assert entries[-1].action == "key.create"
    assert entries[-1].target == created["id"]
    assert "secret_key" not in str(entries[-1].detail)

    asyncio.run(api_keys.revoke_api_key(created["id"], db=session))
    assert _entries(session)[-1].action == "key.revoke"


def test_policy_updates_are_recorded(session):
    from app.services.rule_engine import rule_engine

    # The endpoint mutates the process-wide engine; restore it so later tests
    # keep the default threshold.
    previous = rule_engine.get_policies()
    try:
        asyncio.run(
            policies.update_security_policies(
                policies.PolicyUpdateRequest(
                    prompt_injection_guard=False,
                    destructive_blocker=True,
                    financial_threshold=100.0,
                    pii_sanitization=True,
                ),
                db=session,
            )
        )
    finally:
        rule_engine.apply_policies(previous)

    entry = _entries(session)[-1]
    assert entry.action == "policy.update"
    assert entry.detail["financial_threshold"] == 100.0


def test_a_failed_audit_write_never_breaks_the_mutation():
    class BrokenSession:
        def add(self, _record):
            raise RuntimeError("disk full")

        def commit(self):
            raise AssertionError("commit must not be reached")

        def rollback(self):
            raise RuntimeError("rollback also failed")

    # Must swallow both failures rather than raising into the endpoint.
    assert audit.record(BrokenSession(), "key.create") is None
