from collections.abc import Iterator
from pathlib import Path

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import settings

connect_args = {"check_same_thread": False} if settings.database_url.startswith("sqlite") else {}
# pool_pre_ping reconnects cleanly when a hosted database has gone to sleep.
engine = create_engine(settings.database_url, connect_args=connect_args, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

# backend/, where alembic.ini and migrations/ live (/app in the Docker image).
BACKEND_DIR = Path(__file__).resolve().parent.parent


class Base(DeclarativeBase):
    pass


class SchemaOutOfDateError(RuntimeError):
    pass


def alembic_config() -> Config:
    return Config(str(BACKEND_DIR / "alembic.ini"))


def check_schema_is_current(bind: Engine) -> None:
    """Refuse to start against a database that hasn't had the latest migrations.

    The app never changes the schema itself: `alembic upgrade head` does, once per deploy.
    """
    expected = set(ScriptDirectory.from_config(alembic_config()).get_heads())
    with bind.connect() as conn:
        current = set(MigrationContext.configure(conn).get_current_heads())
    if current != expected:
        raise SchemaOutOfDateError(
            f"The database is at migration {', '.join(sorted(current)) or '(none)'}, but this "
            f"code needs {', '.join(sorted(expected))}. Run `alembic upgrade head` in backend/."
        )


def new_session() -> Session:
    """A session outside a request: background jobs, the cache and rate limits use this.

    Looks SessionLocal up when called, so tests can point it at their own database.
    """
    return SessionLocal()


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
