"""Retention is a promise the console has always made but never kept.

``retention_days`` was stored and displayed, yet nothing deleted old audit rows.
These tests pin the sweep: the window is parsed defensively, only expired rows
are removed, and the stored setting drives the cutoff.
"""

import os
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("GATEWAY_API_KEY", "test-admin-key")

from app.models.db_models import ActionAuditLog  # noqa: E402
from app.services import config_store, retention  # noqa: E402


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


def _audit_row(workflow_id: str, created_at: datetime) -> ActionAuditLog:
    return ActionAuditLog(
        workflow_id=workflow_id,
        proposed_action="issue_refund",
        parameters={"amount": 10},
        status="auto_approved",
        risk_level="standard",
        reason="benign",
        latency_ms=0.02,
        created_at=created_at,
    )


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("30", 30),
        (" 365 ", 365),
        ("", retention.DEFAULT_RETENTION_DAYS),
        (None, retention.DEFAULT_RETENTION_DAYS),
        ("not-a-number", retention.DEFAULT_RETENTION_DAYS),
        ("0", retention.MIN_RETENTION_DAYS),
        ("-5", retention.MIN_RETENTION_DAYS),
    ],
)
def test_retention_days_are_parsed_defensively(raw, expected):
    assert retention.parse_retention_days(raw) == expected


def test_purge_removes_only_rows_outside_the_window(session):
    now = datetime(2026, 6, 1, tzinfo=timezone.utc)
    session.add(_audit_row("expired", now - timedelta(days=120)))
    session.add(_audit_row("recent", now - timedelta(days=10)))
    session.commit()

    removed = retention.purge_expired_audit_logs(session, retention_days=90, now=now)

    assert removed == 1
    remaining = session.exec(select(ActionAuditLog)).all()
    assert [row.workflow_id for row in remaining] == ["recent"]


def test_purge_is_a_no_op_when_everything_is_inside_the_window(session):
    now = datetime(2026, 6, 1, tzinfo=timezone.utc)
    session.add(_audit_row("fresh", now - timedelta(days=1)))
    session.commit()

    assert retention.purge_expired_audit_logs(session, retention_days=30, now=now) == 0
    assert len(session.exec(select(ActionAuditLog)).all()) == 1


def test_sweep_uses_the_configured_retention_window(session):
    now = datetime(2026, 6, 1, tzinfo=timezone.utc)
    session.add(_audit_row("forty-days", now - timedelta(days=40)))
    session.commit()

    config_store.save_settings(session, {"retention_days": "90"})
    assert retention.sweep(session, now=now) == 0

    config_store.save_settings(session, {"retention_days": "30"})
    assert retention.sweep(session, now=now) == 1
