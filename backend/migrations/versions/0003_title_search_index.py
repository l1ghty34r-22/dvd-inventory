"""Trigram index on movies.title, so searching a shelf for part of a title uses an index.

`title ILIKE '%matrix%'` can't use an ordinary index (the match can start anywhere), so
PostgreSQL reads every title. pg_trgm splits titles into three-letter pieces and a GIN index
over them finds the matches directly. pg_trgm is a trusted extension (PostgreSQL 13+), so the
database's owner can enable it; no superuser needed.

Other databases (SQLite in development and tests) get a plain index of the same name, so the
schema still matches the models there.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-06
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
        op.create_index(
            "ix_movies_title_trgm",
            "movies",
            ["title"],
            postgresql_using="gin",
            postgresql_ops={"title": "gin_trgm_ops"},
            if_not_exists=True,
        )
    else:
        op.create_index("ix_movies_title_trgm", "movies", ["title"], if_not_exists=True)


def downgrade() -> None:
    op.drop_index("ix_movies_title_trgm", table_name="movies")
    # The extension stays: other things may use it, and leaving it does no harm.
