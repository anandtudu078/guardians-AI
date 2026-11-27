"""Add the operator (control-plane) audit trail.

Revision ID: 0004_control_plane_audit
Revises: 0003_rate_limit_counters
Create Date: 2026-11-27
"""

from alembic import op

revision = "0004_control_plane_audit"
down_revision = "0003_rate_limit_counters"
branch_labels = None
depends_on = None


def upgrade() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute(
            """
            CREATE TABLE IF NOT EXISTS control_plane_audit_logs (
                id SERIAL PRIMARY KEY,
                action VARCHAR NOT NULL,
                target VARCHAR NOT NULL DEFAULT '',
                actor VARCHAR NOT NULL DEFAULT 'admin',
                detail JSON NOT NULL DEFAULT '{}'::json,
                created_at TIMESTAMPTZ NOT NULL DEFAULT now()
            )
            """
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_control_plane_audit_logs_action "
            "ON control_plane_audit_logs (action)"
        )
        op.execute(
            "CREATE INDEX IF NOT EXISTS ix_control_plane_audit_logs_created_at "
            "ON control_plane_audit_logs (created_at)"
        )
    elif dialect == "sqlite":
        # create_all builds the table for the test suite.
        return
    else:
        op.execute(
            "CREATE TABLE IF NOT EXISTS control_plane_audit_logs ("
            "id INTEGER PRIMARY KEY, action VARCHAR NOT NULL, "
            "target VARCHAR NOT NULL DEFAULT '', actor VARCHAR NOT NULL DEFAULT 'admin', "
            "detail JSON NOT NULL, created_at TIMESTAMP NOT NULL)"
        )


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("DROP TABLE IF EXISTS control_plane_audit_logs")
