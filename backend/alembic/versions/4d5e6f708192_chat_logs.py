"""chat logs

Revision ID: 4d5e6f708192
Revises: 3c4d5e6f7081
Create Date: 2025-12-25

"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "4d5e6f708192"
down_revision = "3c4d5e6f7081"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chatmessagerecord",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("timestamp", sa.DateTime(), nullable=False),
        sa.Column("role", sa.String(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
    )
    op.create_index("ix_chatmessagerecord_user_id", "chatmessagerecord", ["user_id"], unique=False)
    op.create_index("ix_chatmessagerecord_timestamp", "chatmessagerecord", ["timestamp"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_chatmessagerecord_timestamp", table_name="chatmessagerecord")
    op.drop_index("ix_chatmessagerecord_user_id", table_name="chatmessagerecord")
    op.drop_table("chatmessagerecord")


