"""profile ui prefs

Revision ID: 3c4d5e6f7081
Revises: 2b3c4d5e6f70
Create Date: 2025-12-25

"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "3c4d5e6f7081"
down_revision = "2b3c4d5e6f70"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("profilerecord") as batch_op:
        batch_op.add_column(sa.Column("avatar_seed", sa.String(), nullable=True))
        batch_op.add_column(sa.Column("ui_prefs_json", sa.Text(), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("profilerecord") as batch_op:
        batch_op.drop_column("ui_prefs_json")
        batch_op.drop_column("avatar_seed")


