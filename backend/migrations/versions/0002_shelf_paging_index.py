"""Index for paging through a shelf: one user's discs, newest first, from where the last page ended.

The shelf list asks for "this user's discs added before (time, id), newest first, 61 of them".
With (user_id, added_at, id) indexed in that order, the database reads exactly those rows,
however deep into the shelf the page is.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-06
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "ix_inventory_items_user_added",
        "inventory_items",
        ["user_id", "added_at", "id"],
        if_not_exists=True,
    )


def downgrade() -> None:
    op.drop_index("ix_inventory_items_user_added", table_name="inventory_items")
