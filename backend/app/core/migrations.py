"""Alembic runner used during application startup.

Schema changes used to be applied by splitting checked-in ``.sql`` files on
semicolons. That has no notion of ordering, no downgrade path, and no record of
what has already run. Alembic now owns the schema; ``SQLModel.create_all`` still
runs first so a brand-new database (and the SQLite test suite) has every table
before revisions are applied.
"""

import logging
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.util.exc import CommandError
from app.core.config import settings

BACKEND_DIR = Path(__file__).resolve().parents[2]
SCRIPT_LOCATION = BACKEND_DIR / "migrations"
ALEMBIC_INI = BACKEND_DIR / "alembic.ini"


def _escape_config_url(url: str) -> str:
    """ConfigParser treats ``%`` as interpolation, so escape it in passwords."""
    return url.replace("%", "%%")


def build_config() -> Config:
    config = Config(str(ALEMBIC_INI))
    config.set_main_option("script_location", str(SCRIPT_LOCATION))
    config.set_main_option("sqlalchemy.url", _escape_config_url(str(settings.DATABASE_URL)))
    return config


def run_migrations() -> None:
    """Bring the database up to the latest revision.

    Raises on failure so startup logging can surface a broken schema instead of
    silently serving requests against a stale one.
    """
    logger = logging.getLogger(__name__)
    try:
        command.upgrade(build_config(), "head")
    except CommandError:
        logger.exception("Alembic could not apply migrations")
        raise
