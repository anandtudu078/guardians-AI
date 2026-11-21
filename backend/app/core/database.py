from app.core.config import settings
from app.core.migrations import run_migrations
from app.services.config_store import seed_defaults
from sqlmodel import Session, SQLModel, create_engine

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

def init_db():
    """
    Creates any missing tables from the SQLModel definitions, then applies
    Alembic revisions.

    create_all only creates missing tables; it never adds columns or indexes to
    an existing table. Alembic owns those changes, so the order matters: tables
    first (fresh database and the SQLite test suite), then revisions.
    """
    SQLModel.metadata.create_all(engine)
    run_migrations()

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