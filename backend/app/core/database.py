from sqlmodel import create_engine, SQLModel, Session
from app.core.config import settings

# Create the SQLModel engine connected to Supabase PostgreSQL
# pool_pre_ping=True ensures stale or dropped connections are automatically reconnected
engine = create_engine(
    str(settings.DATABASE_URL),
    echo=True,  # Logs SQL statements to the console for easy debugging during development
    pool_pre_ping=True
)

def init_db():
    """
    Creates database tables based on our SQLModel definitions.
    Called on application startup.
    """
    SQLModel.metadata.create_all(engine)

def get_session():
    """
    FastAPI dependency injection function that yields a transactional
    database session for API requests.
    """
    with Session(engine) as session:
        yield session