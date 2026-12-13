"""Query-surface tests for the audit trail.

The console used to fetch the newest 20 rows and compute its KPI cards from that
window, so the numbers described the page rather than the audit table. These
tests pin the server-side filters, pagination, aggregate summary, and CSV
export.
"""

import asyncio
import csv
import io
import os

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("GATEWAY_API_KEY", "test-admin-key")

from app.api.v1.endpoints import intercept as intercept_endpoint  # noqa: E402
from app.models.db_models import ActionAuditLog  # noqa: E402


@pytest.fixture()
def session():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all(
            [
                ActionAuditLog(
                    api_key_id="key_alpha",
                    workflow_id="wf-alpha",
                    proposed_action="issue_refund",
                    parameters={"amount": 5000},
                    status="sanitized_and_continued",
                    risk_level="critical",
                    reason="Amount capped",
                    latency_ms=0.02,
                ),
                ActionAuditLog(
                    api_key_id="key_alpha",
                    workflow_id="wf-alpha",
                    proposed_action="send_email",
                    parameters={"to": "[REDACTED_EMAIL]"},
                    status="sanitized_and_continued",
                    risk_level="critical",
                    reason="PII scrubbed",
                    latency_ms=0.04,
                ),
                ActionAuditLog(
                    api_key_id="key_beta",
                    workflow_id="wf-beta",
                    proposed_action="lookup_order",
                    parameters={"order_id": "ORD-1"},
                    status="auto_approved",
                    risk_level="standard",
                    reason="Passed all deterministic safety checks.",
                    latency_ms=0.01,
                ),
            ]
        )
        db.commit()
        yield db


def test_filters_narrow_by_key_workflow_and_risk(session):
    rows = asyncio.run(
        intercept_endpoint.get_audit_logs(
            limit=20,
            offset=0,
            api_key_id="key_alpha",
            risk_level="critical",
            db=session,
        )
    )
    assert len(rows) == 2

    rows = asyncio.run(
        intercept_endpoint.get_audit_logs(
            limit=20, offset=0, workflow_id="wf-beta", db=session
        )
    )
    assert [row.proposed_action for row in rows] == ["lookup_order"]


def test_search_matches_reason_and_action(session):
    rows = asyncio.run(
        intercept_endpoint.get_audit_logs(limit=20, offset=0, q="pii", db=session)
    )
    assert len(rows) == 1
    assert rows[0].workflow_id == "wf-alpha"

    rows = asyncio.run(
        intercept_endpoint.get_audit_logs(limit=20, offset=0, q="refund", db=session)
    )
    assert len(rows) == 1
    assert rows[0].proposed_action == "issue_refund"


def test_pagination_returns_distinct_pages(session):
    first = asyncio.run(
        intercept_endpoint.get_audit_logs(limit=2, offset=0, db=session)
    )
    second = asyncio.run(
        intercept_endpoint.get_audit_logs(limit=2, offset=2, db=session)
    )

    assert len(first) == 2
    assert len(second) == 1
    assert {row.id for row in first}.isdisjoint({row.id for row in second})


def test_summary_aggregates_the_whole_filtered_set(session):
    summary = asyncio.run(
        intercept_endpoint.get_audit_summary(
            api_key_id="key_alpha", db=session
        )
    )

    assert summary["total"] == 2
    assert summary["sanitized"] == 2
    assert summary["blocked"] == 0
    assert summary["continuity_rate"] == 100.0
    assert summary["avg_latency_ms"] == pytest.approx(0.03)
    assert summary["by_risk"]["critical"] == 2


def test_export_returns_csv_with_the_filtered_rows(session):
    response = asyncio.run(
        intercept_endpoint.export_audit_logs(
            workflow_id="wf-beta", db=session
        )
    )

    text = response.body.decode("utf-8")
    rows = list(csv.reader(io.StringIO(text)))

    assert rows[0][0] == "id"
    assert "sanitized_parameters" in rows[0]
    assert len(rows) == 2  # header + one matching row
    assert rows[1][2] == "wf-beta"
    assert "attachment" in response.headers["Content-Disposition"]


def test_export_neutralizes_spreadsheet_formulas(session):
    """Caller-controlled cells must not execute as formulas when opened.

    ``workflow_id`` comes straight from the agent request, so an export opened
    in Excel or Sheets could otherwise run a ``=HYPERLINK`` or DDE payload.
    """
    session.add(
        ActionAuditLog(
            api_key_id="key_formula",
            workflow_id='=HYPERLINK("http://example.test","click")',
            proposed_action="@SUM(1+1)",
            parameters={"amount": 1},
            status="sanitized_and_continued",
            risk_level="standard",
            reason="-2+3",
            latency_ms=0.01,
        )
    )
    session.commit()

    response = asyncio.run(
        intercept_endpoint.export_audit_logs(api_key_id="key_formula", db=session)
    )
    rows = list(csv.reader(io.StringIO(response.body.decode("utf-8"))))

    assert len(rows) == 2
    assert rows[1][2] == "'=HYPERLINK(\"http://example.test\",\"click\")"
    assert rows[1][3] == "'@SUM(1+1)"
    assert rows[1][6] == "'-2+3"
    # The JSON snapshot is data, not a formula cell.
    assert rows[1][9].startswith("{")
