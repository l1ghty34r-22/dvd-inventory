"""Demo accounts: users.is_demo marks the throwaway accounts made by "Try the demo".

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-06
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | Sequence[str] | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _has_column() -> bool:
    columns = sa.inspect(op.get_bind()).get_columns("users")
    return any(column["name"] == "is_demo" for column in columns)


def upgrade() -> None:
    # Checks first, so a database already made from the models still upgrades cleanly.
    if not _has_column():
        op.add_column(
            "users",
            sa.Column("is_demo", sa.Boolean(), nullable=False, server_default="0"),
        )


def downgrade() -> None:
    # Demo accounts have no password and can't be told apart without the column: remove them.
    op.execute("DELETE FROM inventory_items WHERE user_id IN (SELECT id FROM users WHERE is_demo)")
    op.execute("DELETE FROM photo_scan_jobs WHERE user_id IN (SELECT id FROM users WHERE is_demo)")
    op.execute("DELETE FROM avatars WHERE user_id IN (SELECT id FROM users WHERE is_demo)")
    op.execute("DELETE FROM users WHERE is_demo")
    with op.batch_alter_table("users") as batch:
        batch.drop_column("is_demo")
