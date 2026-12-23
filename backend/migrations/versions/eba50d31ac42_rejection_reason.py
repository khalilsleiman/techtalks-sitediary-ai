"""Keep the rejection reason on its repair attempt."""

import sqlalchemy as sa
from alembic import op

revision = "eba50d31ac42"
down_revision = "6b0dd11b43c4"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("repair_submissions", sa.Column("rejection_reason", sa.Text()))
    # Legacy rejections may have no recorded reason. Enforce on new writes.
    op.create_check_constraint(
        "ck_repair_reason",
        "repair_submissions",
        "(decision IS DISTINCT FROM 'Rejected' AND rejection_reason IS NULL) OR (decision IS NOT DISTINCT FROM 'Rejected' AND rejection_reason IS NOT NULL AND rejection_reason ~ '[^[:space:]]')",
        postgresql_not_valid=True,
    )


def downgrade():
    op.drop_constraint("ck_repair_reason", "repair_submissions", type_="check")
    op.drop_column("repair_submissions", "rejection_reason")
