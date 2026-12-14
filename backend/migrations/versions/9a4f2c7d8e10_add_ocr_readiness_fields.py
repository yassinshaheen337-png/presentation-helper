"""add OCR readiness and search fields

Revision ID: 9a4f2c7d8e10
Revises: 7c1f4a2d9b60
Create Date: 2026-11-18 00:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "9a4f2c7d8e10"
down_revision: str | None = "7c1f4a2d9b60"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("book_pages", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("ocr_candidate", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.add_column(
            sa.Column(
                "ocr_candidate_reason",
                sa.String(length=500),
                nullable=False,
                server_default="",
            )
        )
        batch_op.add_column(sa.Column("ocr_text", sa.Text(), nullable=True))
        batch_op.add_column(
            sa.Column("ocr_state", sa.String(length=24), nullable=False, server_default="")
        )
        batch_op.add_column(sa.Column("corrected_by", sa.String(length=36), nullable=True))
        batch_op.add_column(sa.Column("corrected_at", sa.DateTime(), nullable=True))

    with op.batch_alter_table("content_blocks", schema=None) as batch_op:
        batch_op.add_column(
            sa.Column("search_text", sa.Text(), nullable=False, server_default="")
        )


def downgrade() -> None:
    with op.batch_alter_table("content_blocks", schema=None) as batch_op:
        batch_op.drop_column("search_text")

    with op.batch_alter_table("book_pages", schema=None) as batch_op:
        batch_op.drop_column("corrected_at")
        batch_op.drop_column("corrected_by")
        batch_op.drop_column("ocr_state")
        batch_op.drop_column("ocr_text")
        batch_op.drop_column("ocr_candidate_reason")
        batch_op.drop_column("ocr_candidate")
