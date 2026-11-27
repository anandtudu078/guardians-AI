"""Add API key scopes, expiry, and soft-revocation columns.

Revision ID: 0005_api_key_lifecycle
Revises: 0004_control_plane_audit
Create Date: 2026-11-27
"""

from alembic import op

revision = "0005_api_key_lifecycle"
down_revision = "0004_control_plane_audit"
branch_labels = None
depends_on = None


def upgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        # create_all builds the current shape for SQLite tests.
        return
    op.execute(
        "ALTER TABLE gateway_api_keys "
        "ADD COLUMN IF NOT EXISTS scopes VARCHAR NOT NULL DEFAULT 'intercept'"
    )
    op.execute(
        "ALTER TABLE gateway_api_keys "
        "ADD COLUMN IF NOT EXISTS expires_at TIMESTAMPTZ"
    )
    op.execute(
        "ALTER TABLE gateway_api_keys "
        "ADD COLUMN IF NOT EXISTS enabled BOOLEAN NOT NULL DEFAULT true"
    )
    op.execute(
        "ALTER TABLE gateway_api_keys "
        "ADD COLUMN IF NOT EXISTS revoked_at TIMESTAMPTZ"
    )


def downgrade() -> None:
    if op.get_bind().dialect.name != "postgresql":
        return
    for column in ("revoked_at", "enabled", "expires_at", "scopes"):
        op.execute(f"ALTER TABLE gateway_api_keys DROP COLUMN IF EXISTS {column}")
