"""Register defects against the existing project and site area tables."""

import sqlalchemy as sa
from alembic import op

revision = "67a2b8d194ce"
down_revision = "76e20a9cdaf7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE SEQUENCE defect_reference_seq")
    op.create_table(
        "defects",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("reference_code", sa.Text(), nullable=False, unique=True),
        sa.Column(
            "project_id",
            sa.Uuid(),
            sa.ForeignKey("projects.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("area_id", sa.Uuid(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False, server_default="Draft"),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.ForeignKeyConstraint(
            ["project_id", "area_id"],
            ["site_areas.project_id", "site_areas.id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "created_by"],
            ["project_members.project_id", "project_members.user_id"],
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint("project_id", "id", name="uq_defects_project_id_id"),
        sa.CheckConstraint(
            "length(btrim(description)) BETWEEN 1 AND 4000",
            name="ck_defect_description",
        ),
        sa.CheckConstraint("version > 0", name="ck_defect_version"),
        sa.CheckConstraint(
            "status IN ('Draft', 'Approved', 'Assigned', 'Repair submitted', 'Rejected', 'Closed')",
            name="ck_defect_status",
        ),
    )
    op.create_index(
        "ix_defects_project_created", "defects", ["project_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_table("defects")
    op.execute("DROP SEQUENCE defect_reference_seq")
