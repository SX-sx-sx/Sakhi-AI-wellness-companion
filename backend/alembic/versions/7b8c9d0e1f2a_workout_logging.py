"""workout logging

Revision ID: 7b8c9d0e1f2a
Revises: 6f708192a3b4
Create Date: 2025-12-26

"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "7b8c9d0e1f2a"
down_revision = "6f708192a3b4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    insp = inspect(bind)

    # Clean up a short-lived table that existed only in early experiments.
    # (Safe no-op when it doesn't exist.)
    if insp.has_table("checkineventrecord"):
        op.drop_table("checkineventrecord")

    # Create workout logging table if it doesn't already exist (dev DBs may have it via create_all()).
    if insp.has_table("workoutrecord"):
        return

    op.create_table(
        "workoutrecord",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("performed_at", sa.DateTime(), nullable=False),
        sa.Column("performed_date", sa.Date(), nullable=False),
        sa.Column("performed_time_min", sa.Integer(), nullable=False),
        sa.Column("activity_id", sa.String(), nullable=True),
        sa.Column("activity", sa.String(), nullable=False),
        sa.Column("category", sa.String(), nullable=False),
        sa.Column("intensity", sa.String(), nullable=False),
        sa.Column("duration_min", sa.Integer(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("source", sa.String(), nullable=False),
    )
    op.create_index("ix_workoutrecord_user_id", "workoutrecord", ["user_id"], unique=False)
    op.create_index("ix_workoutrecord_performed_at", "workoutrecord", ["performed_at"], unique=False)
    op.create_index("ix_workoutrecord_performed_date", "workoutrecord", ["performed_date"], unique=False)
    op.create_index("ix_workoutrecord_performed_time_min", "workoutrecord", ["performed_time_min"], unique=False)
    op.create_index("ix_workoutrecord_activity_id", "workoutrecord", ["activity_id"], unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    insp = inspect(bind)
    if not insp.has_table("workoutrecord"):
        return
    op.drop_index("ix_workoutrecord_activity_id", table_name="workoutrecord")
    op.drop_index("ix_workoutrecord_performed_time_min", table_name="workoutrecord")
    op.drop_index("ix_workoutrecord_performed_date", table_name="workoutrecord")
    op.drop_index("ix_workoutrecord_performed_at", table_name="workoutrecord")
    op.drop_index("ix_workoutrecord_user_id", table_name="workoutrecord")
    op.drop_table("workoutrecord")


