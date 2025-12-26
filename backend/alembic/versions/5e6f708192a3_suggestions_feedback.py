"""suggestions + feedback logs

Revision ID: 5e6f708192a3
Revises: 4d5e6f708192
Create Date: 2025-12-25

"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "5e6f708192a3"
down_revision = "4d5e6f708192"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "suggestionrecord",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("timestamp", sa.DateTime(), nullable=False),
        sa.Column("checkin_date", sa.Date(), nullable=True),
        sa.Column("source", sa.String(), nullable=False),
        sa.Column("primary_id", sa.String(), nullable=True),
        sa.Column("primary_category", sa.String(), nullable=False),
        sa.Column("primary_intensity", sa.String(), nullable=False),
        sa.Column("primary_duration_min", sa.Integer(), nullable=False),
        sa.Column("suggestion_json", sa.Text(), nullable=False),
    )
    op.create_index("ix_suggestionrecord_user_id", "suggestionrecord", ["user_id"], unique=False)
    op.create_index("ix_suggestionrecord_timestamp", "suggestionrecord", ["timestamp"], unique=False)
    op.create_index("ix_suggestionrecord_checkin_date", "suggestionrecord", ["checkin_date"], unique=False)
    op.create_index("ix_suggestionrecord_primary_id", "suggestionrecord", ["primary_id"], unique=False)

    op.create_table(
        "feedbackrecord",
        sa.Column("id", sa.Integer(), primary_key=True, nullable=False),
        sa.Column("user_id", sa.String(), nullable=False),
        sa.Column("timestamp", sa.DateTime(), nullable=False),
        sa.Column("checkin_date", sa.Date(), nullable=True),
        sa.Column("perceived_effort", sa.String(), nullable=False),
        sa.Column("enjoyment", sa.String(), nullable=False),
        sa.Column("pain_after", sa.String(), nullable=False),
        sa.Column("completed", sa.Boolean(), nullable=False),
    )
    op.create_index("ix_feedbackrecord_user_id", "feedbackrecord", ["user_id"], unique=False)
    op.create_index("ix_feedbackrecord_timestamp", "feedbackrecord", ["timestamp"], unique=False)
    op.create_index("ix_feedbackrecord_checkin_date", "feedbackrecord", ["checkin_date"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_feedbackrecord_checkin_date", table_name="feedbackrecord")
    op.drop_index("ix_feedbackrecord_timestamp", table_name="feedbackrecord")
    op.drop_index("ix_feedbackrecord_user_id", table_name="feedbackrecord")
    op.drop_table("feedbackrecord")

    op.drop_index("ix_suggestionrecord_primary_id", table_name="suggestionrecord")
    op.drop_index("ix_suggestionrecord_checkin_date", table_name="suggestionrecord")
    op.drop_index("ix_suggestionrecord_timestamp", table_name="suggestionrecord")
    op.drop_index("ix_suggestionrecord_user_id", table_name="suggestionrecord")
    op.drop_table("suggestionrecord")


