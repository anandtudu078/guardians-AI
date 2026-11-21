"""Add integration_targets.forward_url for opt-in connector execution.

Forward mode needs a destination that is distinct from ``endpoint`` (which the
console displays as the intercept URL an agent calls).

Revision ID: 0002_integration_forward_url
Revises: 0001_baseline
Create Date: 2026-11-21
"""

import sqlalchemy as sa
from alembic import op

revision = "0002_integration_forward_url"
down_revision = "0001_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    dialect = op.get_bind().dialect.name
    if dialect == "postgresql":
        op.execute(
            "ALTER TABLE integration_targets "
            "ADD COLUMN IF NOT EXISTS forward_url VARCHAR"
        )
    elif dialect == "sqlite":
        # The test suite builds the table from the models, so the column is
        # already present and adding it again would fail.
        return
    else:
        op.add_column("integration_targets", sa.Column("forward_url", sa.String()))


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    op.execute("ALTER TABLE integration_targets DROP COLUMN IF EXISTS forward_url")
