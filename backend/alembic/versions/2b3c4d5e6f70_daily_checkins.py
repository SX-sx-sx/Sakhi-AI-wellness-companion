"""daily check-ins table

Revision ID: 2b3c4d5e6f70
Revises: 1a2b3c4d5e6f
Create Date: 2025-12-24

"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "2b3c4d5e6f70"
down_revision = "1a2b3c4d5e6f"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "dailycheckinrecord",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("checkin_date", sa.Date(), nullable=False),
        sa.Column("timestamp", sa.DateTime(), nullable=False),
        sa.Column("state_json", sa.Text(), nullable=False),
        sa.UniqueConstraint("user_id", "checkin_date", name="uix_checkin_user_date"),
    )
    op.create_index("ix_dailycheckinrecord_user_id", "dailycheckinrecord", ["user_id"], unique=False)
    op.create_index("ix_dailycheckinrecord_checkin_date", "dailycheckinrecord", ["checkin_date"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_dailycheckinrecord_checkin_date", table_name="dailycheckinrecord")
    op.drop_index("ix_dailycheckinrecord_user_id", table_name="dailycheckinrecord")
    op.drop_table("dailycheckinrecord")


