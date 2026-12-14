"""add raw_text_original to book_pages

Revision ID: 7c1f4a2d9b60
Revises: b33515c8e35a
Create Date: 2026-11-11 00:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "7c1f4a2d9b60"
down_revision: str | None = "b33515c8e35a"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("book_pages", schema=None) as batch_op:
        batch_op.add_column(sa.Column("raw_text_original", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("book_pages", schema=None) as batch_op:
        batch_op.drop_column("raw_text_original")
