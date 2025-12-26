"""initial tables

Revision ID: 1a2b3c4d5e6f
Revises:
Create Date: 2025-12-24

"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "1a2b3c4d5e6f"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "profilerecord",
        sa.Column("user_id", sa.String(), primary_key=True, nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("pin_hash", sa.String(), nullable=True),
    )

    op.create_table(
        "staterecord",
        sa.Column("user_id", sa.String(), primary_key=True, nullable=False),
        sa.Column("state_json", sa.Text(), nullable=False),
    )

    op.create_table(
        "historyrecord",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("timestamp", sa.DateTime(), nullable=False),
        sa.Column("state_json", sa.Text(), nullable=False),
    )

    op.create_table(
        "sessionrecord",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("token_hash", sa.String(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("last_used_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_sessionrecord_user_id", "sessionrecord", ["user_id"], unique=False)
    op.create_index("ix_sessionrecord_token_hash", "sessionrecord", ["token_hash"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_sessionrecord_token_hash", table_name="sessionrecord")
    op.drop_index("ix_sessionrecord_user_id", table_name="sessionrecord")
    op.drop_table("sessionrecord")
    op.drop_table("historyrecord")
    op.drop_table("staterecord")
    op.drop_table("profilerecord")


