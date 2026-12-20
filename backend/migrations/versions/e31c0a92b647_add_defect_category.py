"""Keep the engineer-confirmed optional defect category."""

import sqlalchemy as sa
from alembic import op

revision = "e31c0a92b647"
down_revision = "ccf26b4df121"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("defects", sa.Column("category", sa.Text(), nullable=True))
    op.create_check_constraint(
        "ck_defect_category", "defects", "category IS NULL OR btrim(category) <> ''"
    )


def downgrade() -> None:
    op.drop_constraint("ck_defect_category", "defects", type_="check")
    op.drop_column("defects", "category")
