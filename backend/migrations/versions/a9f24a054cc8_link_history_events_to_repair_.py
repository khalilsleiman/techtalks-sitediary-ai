"""Link history events to repair submissions.

Replaces the temporary "submission_id IS NULL" rule with the real
composite foreign key, now that repair_submissions exists.
"""

from alembic import op

revision = "a9f24a054cc8"
down_revision = "f4c2a9d17b30"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint(
        "ck_history_pending_repair_schema",
        "defect_status_history",
        type_="check",
    )
    op.create_foreign_key(
        "fk_history_repair_submission",
        "defect_status_history",
        "repair_submissions",
        ["defect_id", "submission_id"],
        ["defect_id", "id"],
        ondelete="RESTRICT",
    )


def downgrade() -> None:
    op.drop_constraint(
        "fk_history_repair_submission",
        "defect_status_history",
        type_="foreignkey",
    )
    op.create_check_constraint(
        "ck_history_pending_repair_schema",
        "defect_status_history",
        "submission_id IS NULL",
    )