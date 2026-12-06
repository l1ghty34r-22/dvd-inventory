"""Photo scans become background jobs; add the TMDB cache and rate-limit counters.

- photo_scan_jobs replaces photo_scans. Existing scans are copied over as finished jobs, so
  today's daily allowances carry on where they were.
- api_cache: answers from TMDB with an expiry (app/cache.py).
- rate_limits: request counters per limit, caller and time window (app/ratelimit.py).

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-06
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _missing(table: str) -> bool:
    return table not in sa.inspect(op.get_bind()).get_table_names()


def upgrade() -> None:
    # Each step checks first, so a database that already has a table (made from the models,
    # say) still upgrades cleanly.
    if _missing("photo_scan_jobs"):
        _create_jobs()
    if not _missing("photo_scans"):
        op.execute(
            "INSERT INTO photo_scan_jobs (id, user_id, status, created_at, finished_at) "
            "SELECT 'scan' || CAST(id AS VARCHAR(20)), user_id, 'done', created_at, created_at "
            "FROM photo_scans"
        )
        op.drop_index("ix_photo_scans_created_at", table_name="photo_scans", if_exists=True)
        op.drop_index("ix_photo_scans_user_id", table_name="photo_scans", if_exists=True)
        op.drop_table("photo_scans")
    if _missing("api_cache"):
        _create_cache()
    if _missing("rate_limits"):
        _create_rate_limits()


def _create_jobs() -> None:
    op.create_table(
        "photo_scan_jobs",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("result", sa.JSON(), nullable=True),
        sa.Column("error", sa.String(300), nullable=True),
    )
    op.create_index("ix_photo_scan_jobs_user_id", "photo_scan_jobs", ["user_id"])
    op.create_index("ix_photo_scan_jobs_created_at", "photo_scan_jobs", ["created_at"])


def _create_cache() -> None:
    op.create_table(
        "api_cache",
        sa.Column("key", sa.String(100), primary_key=True),
        sa.Column("value", sa.JSON(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_api_cache_expires_at", "api_cache", ["expires_at"])


def _create_rate_limits() -> None:
    op.create_table(
        "rate_limits",
        sa.Column("key", sa.String(255), primary_key=True),
        sa.Column("count", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_rate_limits_expires_at", "rate_limits", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_rate_limits_expires_at", table_name="rate_limits")
    op.drop_table("rate_limits")
    op.drop_index("ix_api_cache_expires_at", table_name="api_cache")
    op.drop_table("api_cache")

    op.create_table(
        "photo_scans",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_photo_scans_user_id", "photo_scans", ["user_id"])
    op.create_index("ix_photo_scans_created_at", "photo_scans", ["created_at"])
    op.execute(
        "INSERT INTO photo_scans (user_id, created_at) "
        "SELECT user_id, created_at FROM photo_scan_jobs WHERE status <> 'failed'"
    )
    op.drop_index("ix_photo_scan_jobs_created_at", table_name="photo_scan_jobs")
    op.drop_index("ix_photo_scan_jobs_user_id", table_name="photo_scan_jobs")
    op.drop_table("photo_scan_jobs")
