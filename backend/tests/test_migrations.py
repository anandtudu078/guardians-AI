"""Smoke tests for the checked-in SQL migrations."""

import os

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("GATEWAY_API_KEY", "test-admin-key")

from app.core import database  # noqa: E402


def test_audit_key_migration_is_present():
    migration_files = sorted(database.MIGRATIONS_DIR.glob("*.sql"))

    assert migration_files, "expected at least one SQL migration"
    sql = "\n".join(path.read_text(encoding="utf-8") for path in migration_files)

    assert "api_key_id" in sql
    assert "idx_action_audit_logs_key_created_at" in sql
    assert "idx_action_audit_logs_workflow_created_at" in sql


def test_init_db_skips_postgres_migrations_on_sqlite():
    # The test database is SQLite; init_db must still create tables and skip
    # the Postgres-specific ALTER/CREATE INDEX statements.
    database.init_db()
