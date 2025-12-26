"""allow multiple check-ins per day

Revision ID: 6f708192a3b4
Revises: 5e6f708192a3
Create Date: 2025-12-25

"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "6f708192a3b4"
down_revision = "5e6f708192a3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # SQLite: use batch mode to change constraints safely.
    with op.batch_alter_table("dailycheckinrecord") as batch_op:
        # Old schema enforced one check-in per day.
        batch_op.drop_constraint("uix_checkin_user_date", type_="unique")
        # New schema: allow multiple per day, keyed by timestamp (minute-resolution in app code).
        batch_op.create_unique_constraint("uix_checkin_user_time", ["user_id", "timestamp"])
        # Ensure timestamp is indexed for fast lookups (e.g., date+time selection).
        batch_op.create_index("ix_dailycheckinrecord_timestamp", ["timestamp"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("dailycheckinrecord") as batch_op:
        batch_op.drop_index("ix_dailycheckinrecord_timestamp")
        batch_op.drop_constraint("uix_checkin_user_time", type_="unique")
        batch_op.create_unique_constraint("uix_checkin_user_date", ["user_id", "checkin_date"])
