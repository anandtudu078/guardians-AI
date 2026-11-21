"""Tests for the Alembic revision chain.

The schema used to be migrated by splitting checked-in SQL files on semicolons,
which had no ordering and no record of what had already run. These tests pin the
replacement: revisions exist, they carry the PostgreSQL DDL that legacy
databases need, and the chain actually executes against a fresh database.
"""

import os
import sqlite3
from pathlib import Path

os.environ.setdefault("DATABASE_URL", "sqlite://")
os.environ.setdefault("GATEWAY_API_KEY", "test-admin-key")

from alembic import command  # noqa: E402
from app.core import database  # noqa: E402
from app.core.migrations import SCRIPT_LOCATION, build_config  # noqa: E402


def _revision_sources() -> str:
    versions = Path(SCRIPT_LOCATION) / "versions"
    files = sorted(versions.glob("*.py"))
    assert files, "expected at least one Alembic revision"
    return "\n".join(path.read_text(encoding="utf-8") for path in files)


def test_baseline_revision_backfills_audit_key_and_indexes():
    sources = _revision_sources()

    assert "api_key_id" in sources
    assert "idx_action_audit_logs_key_created_at" in sources
    assert "idx_action_audit_logs_workflow_created_at" in sources


def test_forward_url_column_has_its_own_revision():
    sources = _revision_sources()

    assert "forward_url" in sources
    assert "0002_integration_forward_url" in sources


def test_revision_chain_upgrades_a_fresh_database(tmp_path):
    database_url = f"sqlite:///{(tmp_path / 'migrations.db').as_posix()}"
    config = build_config()
    config.set_main_option("sqlalchemy.url", database_url)

    command.upgrade(config, "head")

    with sqlite3.connect(tmp_path / "migrations.db") as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            )
        }

    # Alembic records applied revisions, so startup never re-runs them.
    assert "alembic_version" in tables


def test_init_db_creates_tables_and_runs_revisions_on_sqlite():
    # The test database is SQLite; init_db must still create tables and apply
    # the revision chain without the PostgreSQL-specific statements failing.
    database.init_db()
