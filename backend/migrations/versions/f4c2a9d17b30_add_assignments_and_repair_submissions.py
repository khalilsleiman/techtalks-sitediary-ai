"""SDA-14: add defect assignments and repair submissions."""

import sqlalchemy as sa
from alembic import op

revision = "f4c2a9d17b30"
down_revision = "e31c0a92b647"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "defect_assignments",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "project_id",
            sa.Uuid(),
            sa.ForeignKey("projects.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("defect_id", sa.Uuid(), nullable=False),
        sa.Column("contractor_id", sa.Uuid(), nullable=False),
        sa.Column("assigned_by", sa.Uuid(), nullable=False),
        sa.Column(
            "assigned_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(
            ["project_id", "defect_id"],
            ["defects.project_id", "defects.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "contractor_id"],
            ["project_members.project_id", "project_members.user_id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "assigned_by"],
            ["project_members.project_id", "project_members.user_id"],
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "defect_id", "id", name="uq_defect_assignments_defect_id_id"
        ),
        sa.CheckConstraint(
            "ended_at IS NULL OR ended_at >= assigned_at",
            name="ck_defect_assignments_period",
        ),
    )
    op.create_index(
        "uq_defect_assignments_current",
        "defect_assignments",
        ["defect_id"],
        unique=True,
        postgresql_where=sa.text("ended_at IS NULL"),
    )
    op.create_index(
        "ix_defect_assignments_contractor_current",
        "defect_assignments",
        ["contractor_id", "ended_at"],
    )

    op.create_table(
        "repair_submissions",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "defect_id",
            sa.Uuid(),
            sa.ForeignKey("defects.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("assignment_id", sa.Uuid(), nullable=False),
        sa.Column("attempt_no", sa.Integer(), nullable=False),
        sa.Column(
            "submitted_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("decision", sa.Text()),
        sa.Column(
            "reviewed_by",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True)),
        sa.ForeignKeyConstraint(
            ["defect_id", "assignment_id"],
            ["defect_assignments.defect_id", "defect_assignments.id"],
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "defect_id", "attempt_no", name="uq_repair_submissions_attempt"
        ),
        sa.UniqueConstraint(
            "defect_id", "id", name="uq_repair_submissions_defect_id_id"
        ),
        sa.CheckConstraint(
            "attempt_no > 0", name="ck_repair_submissions_attempt_positive"
        ),
        sa.CheckConstraint(
            "decision IS NULL OR decision IN ('Rejected', 'Verified')",
            name="ck_repair_submissions_decision",
        ),
        sa.CheckConstraint(
            "(decision IS NULL AND reviewed_by IS NULL AND reviewed_at IS NULL)"
            " OR (decision IS NOT NULL AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)",
            name="ck_repair_submissions_review_complete",
        ),
    )


def downgrade() -> None:
    op.drop_table("repair_submissions")
    op.drop_index(
        "ix_defect_assignments_contractor_current", table_name="defect_assignments"
    )
    op.drop_index("uq_defect_assignments_current", table_name="defect_assignments")
    op.drop_table("defect_assignments")
