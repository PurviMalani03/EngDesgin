# db/session.py
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from config.settings import DATABASE_URL
from db.base import Base

is_sqlite = DATABASE_URL.startswith("sqlite")

engine = create_engine(
    DATABASE_URL,
    connect_args={"check_same_thread": False} if is_sqlite else {},
    future=True,
)

# Enforce foreign key constraints in SQLite
if is_sqlite:
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
    future=True,
)


def init_db() -> None:
    """Create all registered tables if they do not exist."""
    from db.models import user_project, component, genealogy  # noqa: F401
    Base.metadata.create_all(bind=engine)


def get_session():
    """Yield a database session with automatic cleanup."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
