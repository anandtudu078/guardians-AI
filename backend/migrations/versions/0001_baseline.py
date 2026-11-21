"""Baseline schema for the Guardians console and audit trail.

This revision adopts Alembic on databases that already exist. Table creation is
still performed by ``SQLModel.metadata.create_all`` during startup, so this
revision only carries the idempotent PostgreSQL statements that the retired
``migrations/001_add_api_key_id_and_indexes.sql`` used to apply. Running it
against a legacy database backfills ``api_key_id`` and its indexes; running it
against a fresh database is a no-op because ``create_all`` already created them.

Revision ID: 0001_baseline
Revises:
Create Date: 2026-11-21
"""

from alembic import op

revision = "0001_baseline"
down_revision = None
branch_labels = None
depends_on = None

POSTGRES_STATEMENTS = (
    "ALTER TABLE action_audit_logs ADD COLUMN IF NOT EXISTS api_key_id VARCHAR",
    "CREATE INDEX IF NOT EXISTS ix_action_audit_logs_api_key_id "
    "ON action_audit_logs (api_key_id)",
    "CREATE INDEX IF NOT EXISTS idx_action_audit_logs_key_created_at "
    "ON action_audit_logs (api_key_id, created_at)",
    "CREATE INDEX IF NOT EXISTS idx_action_audit_logs_workflow_created_at "
    "ON action_audit_logs (workflow_id, created_at)",
)


def upgrade() -> None:
    # SQLite is only used by the test suite, where create_all already produces
    # the current shape; these statements are PostgreSQL-specific.
    if op.get_bind().dialect.name != "postgresql":
        return
    for statement in POSTGRES_STATEMENTS:
        op.execute(statement)


def downgrade() -> None:
    # The baseline is additive and idempotent; dropping the indexes or column
    # here would destroy data on databases that predate this revision.
    pass
