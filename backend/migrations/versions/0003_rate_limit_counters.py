"""Add the shared rate-limit counter table.

Revision ID: 0003_rate_limit_counters
Revises: 0002_integration_forward_url
Create Date: 2026-11-27
"""

from alembic import op

revision = "0003_rate_limit_counters"
down_revision = "0002_integration_forward_url"
branch_labels = None
depends_on = None


def upgrade() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute(
            """
            CREATE TABLE IF NOT EXISTS rate_limit_counters (
                identity VARCHAR NOT NULL,
                window_start INTEGER NOT NULL,
                count INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (identity, window_start)
            )
            """
        )
    elif dialect == "sqlite":
        # create_all already builds the table for the test suite.
        return
    else:
        op.execute(
            "CREATE TABLE IF NOT EXISTS rate_limit_counters ("
            "identity VARCHAR NOT NULL, window_start INTEGER NOT NULL, "
            "count INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (identity, window_start))"
        )


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("DROP TABLE IF EXISTS rate_limit_counters")
