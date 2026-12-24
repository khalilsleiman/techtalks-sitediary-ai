"""repair notes on repair submissions

Revision ID: 9b1e2c3d4f50
Revises: f13c28d93e92
"""

import sqlalchemy as sa
from alembic import op

revision = "9b1e2c3d4f50"
down_revision = "f13c28d93e92"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("repair_submissions", sa.Column("notes", sa.Text(), nullable=True))
    op.create_check_constraint(
        "ck_repair_submissions_notes_length",
        "repair_submissions",
        "notes IS NULL OR length(notes) <= 4000",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_repair_submissions_notes_length", "repair_submissions", type_="check"
    )
    op.drop_column("repair_submissions", "notes")
