"""add page layout snapshots

Revision ID: c4b7e1a9d2f3
Revises: 9a4f2c7d8e10
Create Date: 2026-11-18 00:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c4b7e1a9d2f3"
down_revision: str | None = "9a4f2c7d8e10"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "page_layouts",
        sa.Column("id", sa.String(length=36), primary_key=True),
        sa.Column(
            "workspace_id",
            sa.String(length=36),
            sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "book_id",
            sa.String(length=36),
            sa.ForeignKey("books.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "page_id",
            sa.String(length=36),
            sa.ForeignKey("book_pages.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("source", sa.String(length=12), nullable=False, server_default="text"),
        sa.Column("engine", sa.String(length=24), nullable=False, server_default="pypdf"),
        sa.Column("layout_version", sa.String(length=24), nullable=False, server_default="layout-1.0"),
        sa.Column("page_width", sa.Float(), nullable=False, server_default="0"),
        sa.Column("page_height", sa.Float(), nullable=False, server_default="0"),
        sa.Column("direction", sa.String(length=8), nullable=False, server_default="ltr"),
        sa.Column("block_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("layout_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("page_id", "source", name="page_layout_source"),
    )
    op.create_index("ix_page_layouts_workspace_id", "page_layouts", ["workspace_id"])
    op.create_index("ix_page_layouts_book_id", "page_layouts", ["book_id"])
    op.create_index("ix_page_layouts_page_id", "page_layouts", ["page_id"])
    op.create_index("ix_page_layouts_book_page", "page_layouts", ["book_id", "page_number"])


def downgrade() -> None:
    op.drop_index("ix_page_layouts_book_page", table_name="page_layouts")
    op.drop_index("ix_page_layouts_page_id", table_name="page_layouts")
    op.drop_index("ix_page_layouts_book_id", table_name="page_layouts")
    op.drop_index("ix_page_layouts_workspace_id", table_name="page_layouts")
    op.drop_table("page_layouts")
