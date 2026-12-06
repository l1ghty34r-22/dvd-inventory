"""Baseline: the schema as it stood when NeverDisc moved to Alembic.

A new, empty database gets every table here.

A database made before Alembic (by create_all() and the old upgrade_schema() at startup, which
includes the live one) is adopted instead: only what it is missing is added (tables, the
columns later versions added, indexes) and nothing is dropped or rewritten. So upgrading the
live database is safe, and no manual `alembic stamp` is needed.

Revision ID: 0001
Revises:
Create Date: 2026-12-06
"""

from collections.abc import Callable, Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _user_fk() -> sa.ForeignKey:
    return sa.ForeignKey("users.id", ondelete="CASCADE")


def _create_users() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("token_version", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("totp_secret", sa.String(64), nullable=True),
        sa.Column("totp_enabled", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("totp_last_step", sa.Integer(), nullable=True),
        sa.Column("recovery_codes", sa.JSON(), nullable=True),
        sa.Column("bio", sa.Text(), nullable=True),
        sa.Column("email_verified", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("failed_logins", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
    )


def _create_avatars() -> None:
    op.create_table(
        "avatars",
        sa.Column("user_id", sa.Integer(), _user_fk(), primary_key=True),
        sa.Column("key", sa.String(32), nullable=False),
        sa.Column("content_type", sa.String(20), nullable=False),
        sa.Column("data", sa.LargeBinary(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )


def _create_movies() -> None:
    op.create_table(
        "movies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("media_type", sa.String(10), nullable=False, server_default="movie"),
        sa.Column("tmdb_id", sa.Integer(), nullable=True),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("year", sa.Integer(), nullable=True),
        sa.Column("poster_url", sa.String(500), nullable=True),
        sa.Column("genres", sa.JSON(), nullable=False),
        sa.Column("runtime", sa.Integer(), nullable=True),
    )


def _create_inventory_items() -> None:
    op.create_table(
        "inventory_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), _user_fk(), nullable=False),
        sa.Column("movie_id", sa.Integer(), sa.ForeignKey("movies.id"), nullable=False),
        sa.Column("format", sa.String(10), nullable=False, server_default="dvd"),
        sa.Column("condition", sa.String(50), nullable=True),
        sa.Column("location", sa.String(100), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("added_at", sa.DateTime(timezone=True), nullable=False),
    )


def _create_photo_scans() -> None:
    op.create_table(
        "photo_scans",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), _user_fk(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def _create_password_resets() -> None:
    op.create_table(
        "password_resets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), _user_fk(), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
    )


def _create_email_verifications() -> None:
    op.create_table(
        "email_verifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), _user_fk(), nullable=False),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
    )


# In dependency order: a table comes after the tables it points at.
TABLES: dict[str, Callable[[], None]] = {
    "users": _create_users,
    "avatars": _create_avatars,
    "movies": _create_movies,
    "inventory_items": _create_inventory_items,
    "photo_scans": _create_photo_scans,
    "password_resets": _create_password_resets,
    "email_verifications": _create_email_verifications,
}

# (name, table, columns, unique)
INDEXES: list[tuple[str, str, list[str], bool]] = [
    ("ix_users_email", "users", ["email"], True),
    ("ix_avatars_key", "avatars", ["key"], True),
    ("ix_movies_tmdb_id", "movies", ["tmdb_id"], False),
    ("ix_movies_title", "movies", ["title"], False),
    ("uq_movies_media_tmdb", "movies", ["media_type", "tmdb_id"], True),
    ("ix_inventory_items_user_id", "inventory_items", ["user_id"], False),
    ("ix_inventory_items_movie_id", "inventory_items", ["movie_id"], False),
    ("ix_photo_scans_user_id", "photo_scans", ["user_id"], False),
    ("ix_photo_scans_created_at", "photo_scans", ["created_at"], False),
    ("ix_password_resets_user_id", "password_resets", ["user_id"], False),
    ("ix_password_resets_token_hash", "password_resets", ["token_hash"], True),
    ("ix_email_verifications_user_id", "email_verifications", ["user_id"], False),
    ("ix_email_verifications_token_hash", "email_verifications", ["token_hash"], True),
]

# Columns added after the first release, which databases made before Alembic may lack.
# Taken from the old upgrade_schema(); the SQL is the same, so the result is too.
LEGACY_COLUMNS: dict[str, dict[str, str]] = {
    "movies": {"media_type": "VARCHAR(10) NOT NULL DEFAULT 'movie'"},
    "users": {
        "token_version": "INTEGER NOT NULL DEFAULT 0",
        "totp_secret": "VARCHAR(64)",
        "totp_enabled": "BOOLEAN NOT NULL DEFAULT FALSE",
        "totp_last_step": "INTEGER",
        "recovery_codes": "JSON",
        "bio": "TEXT",
        "failed_logins": "INTEGER NOT NULL DEFAULT 0",
        # Accounts made before email confirmation existed count as confirmed.
        "email_verified": "BOOLEAN NOT NULL DEFAULT TRUE",
        "locked_until": "TIMESTAMP WITH TIME ZONE",
    },
    "inventory_items": {"format": "VARCHAR(10) NOT NULL DEFAULT 'dvd'"},
}


def _inspector() -> sa.engine.Inspector:
    # A fresh one each time: an inspector caches what it has already looked up.
    return sa.inspect(op.get_bind())


def upgrade() -> None:
    existing = set(_inspector().get_table_names())

    # 1. Bring tables from before Alembic up to date.
    for table, columns in LEGACY_COLUMNS.items():
        if table not in existing:
            continue
        have = {column["name"] for column in _inspector().get_columns(table)}
        for name, definition in columns.items():
            if name not in have:
                op.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")

    # The first release made tmdb_id unique on its own, but TV ids clash with film ids.
    if "movies" in existing:
        old = {ix["name"]: ix for ix in _inspector().get_indexes("movies")}.get("ix_movies_tmdb_id")
        if old is not None and old.get("unique"):
            op.drop_index("ix_movies_tmdb_id", table_name="movies")

    # 2. Create the tables that don't exist yet (all of them, on a new database).
    for table, create in TABLES.items():
        if table not in existing:
            create()

    # 3. Add any index that is missing.
    for name, table, columns, unique in INDEXES:
        if name not in {ix["name"] for ix in _inspector().get_indexes(table)}:
            op.create_index(name, table, columns, unique=unique)


def downgrade() -> None:
    # Back to an empty database: this deletes everything. Only for development and tests.
    for table in reversed(TABLES):
        op.drop_table(table)
