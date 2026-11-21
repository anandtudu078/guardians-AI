"""Real PostgreSQL smoke test for the checked-in migrations.

The rest of the suite runs against SQLite, which cannot prove that the
PostgreSQL-specific ALTER/CREATE INDEX statements apply or that JSON columns
round-trip. This module only runs when DATABASE_URL is a PostgreSQL URL, which
`make test-pg` and CI provide through a compose service.
"""

import os

import pytest
from sqlalchemy import text
from sqlmodel import Session, select

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("GATEWAY_API_KEY", "test-admin-key")

from app.core.config import settings  # noqa: E402
from app.core.database import engine, init_db  # noqa: E402
from app.models.db_models import ActionAuditLog  # noqa: E402

pytestmark = pytest.mark.skipif(
    not settings.DATABASE_URL.startswith("postgresql"),
    reason="requires PostgreSQL; run `make test-pg`",
)


def test_migrations_create_columns_and_indexes():
    init_db()

    with engine.connect() as connection:
        columns = {
            row[0]
            for row in connection.execute(
                text(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_name = 'action_audit_logs'"
                )
            )
        }
        indexes = {
            row[0]
            for row in connection.execute(
                text(
                    "SELECT indexname FROM pg_indexes "
                    "WHERE tablename = 'action_audit_logs'"
                )
            )
        }

    assert "api_key_id" in columns
    assert {
        "idx_action_audit_logs_key_created_at",
        "idx_action_audit_logs_workflow_created_at",
    } <= indexes


def test_json_payload_and_key_attribution_round_trip():
    init_db()

    with Session(engine) as session:
        record = ActionAuditLog(
            api_key_id="key-smoke",
            workflow_id="wf-postgres-smoke",
            proposed_action="issue_refund",
            parameters={"amount": 5000, "nested": {"email": "[REDACTED_EMAIL]"}},
            status="sanitized_and_continued",
            risk_level="high",
            reason="smoke test",
            latency_ms=0.031,
        )
        session.add(record)
        session.commit()
        session.refresh(record)

        fetched = session.exec(
            select(ActionAuditLog).where(
                ActionAuditLog.workflow_id == "wf-postgres-smoke"
            )
        ).one()

        assert fetched.api_key_id == "key-smoke"
        assert fetched.parameters["nested"]["email"] == "[REDACTED_EMAIL]"
        assert fetched.latency_ms == pytest.approx(0.031)

        session.delete(fetched)
        session.commit()
