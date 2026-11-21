import logging
from pathlib import Path

from app.core.config import settings
from app.services.config_store import seed_defaults
from sqlalchemy import text
from sqlmodel import Session, SQLModel, create_engine

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "migrations"

# Create the SQLModel engine connected to Supabase PostgreSQL
# pool_pre_ping=True ensures stale or dropped connections are automatically reconnected
engine = create_engine(
    str(settings.DATABASE_URL),
    echo=settings.SQL_ECHO,  # Opt-in SQL logging; off by default so production logs stay clean
    pool_pre_ping=True,
    # Bound the handshake so /health answers 503 promptly instead of hanging
    # when the database host is unreachable. libpq-only: SQLite rejects it.
    connect_args=(
        {"connect_timeout": 5}
        if str(settings.DATABASE_URL).startswith("postgresql")
        else {}
    ),
)

def _apply_sql_migrations():
    """
    Apply checked-in SQL migrations after create_all.

    create_all only creates missing tables; it never adds columns or indexes to
    an existing table. These statements are idempotent so they are safe to run
    on every startup and cover deployments that predate the api_key_id column.
    """
    if engine.dialect.name != "postgresql":
        return

    logger = logging.getLogger(__name__)
    for migration_file in sorted(MIGRATIONS_DIR.glob("*.sql")):
        statements = [
            statement.strip()
            for statement in migration_file.read_text(encoding="utf-8").split(";")
            if statement.strip()
        ]
        with engine.begin() as connection:
            for statement in statements:
                connection.execute(text(statement))
        logger.info("Applied database migration %s", migration_file.name)


def init_db():
    """
    Creates database tables based on our SQLModel definitions and applies
    idempotent schema migrations. Called on application startup.
    """
    SQLModel.metadata.create_all(engine)
    _apply_sql_migrations()

    # Populate the settings/policy/integration defaults on a fresh database so
    # the console has something meaningful to render on first boot.
    with Session(engine) as session:
        seed_defaults(session)

def get_session():
    """
    FastAPI dependency injection function that yields a transactional
    database session for API requests.
    """
    with Session(engine) as session:
        yield session