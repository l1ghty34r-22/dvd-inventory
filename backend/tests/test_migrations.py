"""The Alembic migrations: they build exactly the schema the models describe, adopt databases
made before Alembic without losing data, and the app refuses to start on an outdated schema.

CI also runs them on real PostgreSQL (`alembic check`); these use SQLite files.
"""

import pytest
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text

from app.database import Base, SchemaOutOfDateError, alembic_config, check_schema_is_current


@pytest.fixture
def db_url(tmp_path) -> str:
    return f"sqlite:///{tmp_path / 'migrations.db'}"


def config_for(url: str):
    config = alembic_config()
    config.attributes["url"] = url
    config.attributes["configure_logger"] = False  # leave pytest's logging alone
    return config


def upgrade(url: str, target: str = "head") -> None:
    command.upgrade(config_for(url), target)


def differences(url: str) -> list:
    """What autogenerate would still change: empty when the database matches the models."""
    engine = create_engine(url)
    with engine.connect() as conn:
        # Column types are compared on PostgreSQL in CI; SQLite reports its own type names.
        context = MigrationContext.configure(conn, opts={"compare_type": False})
        diffs = compare_metadata(context, Base.metadata)
    engine.dispose()
    return diffs


def test_one_head():
    assert len(ScriptDirectory.from_config(alembic_config()).get_heads()) == 1


def test_new_database_matches_the_models(db_url):
    upgrade(db_url)
    assert differences(db_url) == []


def test_upgrade_twice_then_down_and_up_again(db_url):
    upgrade(db_url)
    upgrade(db_url)  # nothing left to do
    command.downgrade(config_for(db_url), "base")
    assert set(inspect(create_engine(db_url)).get_table_names()) == {"alembic_version"}
    upgrade(db_url)
    assert differences(db_url) == []


def test_adopts_a_database_made_by_create_all(db_url):
    """The live database: made by create_all() before Alembic, with data in it."""
    engine = create_engine(db_url)
    Base.metadata.create_all(engine)
    with engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO users (email, password_hash, created_at, email_verified) "
                "VALUES ('keep@me.com', 'x', '2026-01-01', 1)"
            )
        )
    upgrade(db_url)
    assert differences(db_url) == []
    with engine.begin() as conn:
        assert conn.execute(text("SELECT email FROM users")).scalar_one() == "keep@me.com"


def test_adopts_a_first_release_database(db_url):
    """A database from before later columns and tables existed (the old upgrade_schema's job)."""
    engine = create_engine(db_url)
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR(255), "
                "password_hash VARCHAR(255), created_at DATETIME)"
            )
        )
        conn.execute(
            text(
                "CREATE TABLE movies (id INTEGER PRIMARY KEY, tmdb_id INTEGER, "
                "title VARCHAR(255), year INTEGER, poster_url VARCHAR(500), genres JSON, "
                "runtime INTEGER)"
            )
        )
        conn.execute(text("CREATE UNIQUE INDEX ix_movies_tmdb_id ON movies (tmdb_id)"))
        conn.execute(
            text(
                "CREATE TABLE inventory_items (id INTEGER PRIMARY KEY, user_id INTEGER, "
                "movie_id INTEGER, condition VARCHAR(50), location VARCHAR(100), notes TEXT, "
                "added_at DATETIME)"
            )
        )
        conn.execute(text("INSERT INTO users (id, email, password_hash) VALUES (1, 'a@b.c', 'x')"))
        conn.execute(
            text("INSERT INTO movies (id, tmdb_id, title, genres) VALUES (1, 949, 'Heat', '[]')")
        )
        conn.execute(text("INSERT INTO inventory_items (user_id, movie_id) VALUES (1, 1)"))

    upgrade(db_url)

    inspector = inspect(engine)
    assert set(Base.metadata.tables) <= set(inspector.get_table_names())
    assert {
        "token_version",
        "totp_secret",
        "totp_enabled",
        "totp_last_step",
        "recovery_codes",
        "bio",
        "failed_logins",
        "email_verified",
        "locked_until",
    } <= {c["name"] for c in inspector.get_columns("users")}
    with engine.begin() as conn:
        user = conn.execute(text("SELECT token_version, totp_enabled, email_verified FROM users"))
        # Accounts from before email confirmation existed count as confirmed.
        assert tuple(user.one()) in {(0, 0, 1), (0, False, True)}
        assert conn.execute(text("SELECT media_type FROM movies")).scalar_one() == "movie"
        assert conn.execute(text("SELECT format FROM inventory_items")).scalar_one() == "dvd"
        # tmdb_id is no longer unique on its own: a TV show may share a film's id.
        conn.execute(
            text(
                "INSERT INTO movies (media_type, tmdb_id, title, genres) "
                "VALUES ('tv', 949, 'Heat: The Series', '[]')"
            )
        )


def test_app_refuses_an_outdated_database(db_url):
    engine = create_engine(db_url)
    with pytest.raises(SchemaOutOfDateError, match="alembic upgrade head"):
        check_schema_is_current(engine)
    upgrade(db_url)
    check_schema_is_current(engine)
