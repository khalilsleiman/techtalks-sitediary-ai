"""Create defect history and preserve the creation event for existing defects."""

import sqlalchemy as sa
from alembic import op

revision = "b2a4d6c8e0f1"
down_revision = "67a2b8d194ce"
branch_labels = None
depends_on = None

STATUSES = "('Draft', 'Approved', 'Assigned', 'Repair submitted', 'Rejected', 'Closed')"


def upgrade() -> None:
    op.create_table(
        "defect_status_history",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "defect_id",
            sa.Uuid(),
            sa.ForeignKey("defects.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("sequence_no", sa.Integer(), nullable=False),
        sa.Column("previous_status", sa.Text()),
        sa.Column("new_status", sa.Text(), nullable=False),
        sa.Column(
            "actor_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "changed_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("submission_id", sa.Uuid()),
        sa.UniqueConstraint(
            "defect_id", "sequence_no", name="uq_history_defect_sequence"
        ),
        sa.CheckConstraint("sequence_no > 0", name="ck_history_sequence_positive"),
        sa.CheckConstraint(f"new_status IN {STATUSES}", name="ck_history_new_status"),
        sa.CheckConstraint(
            f"previous_status IS NULL OR previous_status IN {STATUSES}",
            name="ck_history_previous_status",
        ),
        # Replace with the submission FK when the repair_submissions table lands.
        sa.CheckConstraint(
            "submission_id IS NULL", name="ck_history_pending_repair_schema"
        ),
    )
    op.create_index(
        "ix_defect_status_history_defect_id", "defect_status_history", ["defect_id"]
    )
    op.execute("""
        INSERT INTO defect_status_history
            (id, defect_id, sequence_no, previous_status, new_status, actor_id, changed_at)
        SELECT gen_random_uuid(), id, 1, NULL, 'Draft', created_by, created_at
        FROM defects
    """)


def downgrade() -> None:
    op.drop_table("defect_status_history")
