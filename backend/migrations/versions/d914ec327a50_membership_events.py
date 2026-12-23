"""Version project membership changes and record their actors."""

import sqlalchemy as sa
from alembic import op

revision = "d914ec327a50"
down_revision = "af13c4db81e2"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "project_members",
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
    )
    op.create_table(
        "membership_events",
        sa.Column("project_id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("actor_id", sa.UUID(), nullable=False),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("previous_role", sa.Text()),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.clock_timestamp(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("project_id", "user_id", "version"),
        sa.ForeignKeyConstraint(
            ["project_id", "user_id"],
            ["project_members.project_id", "project_members.user_id"],
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["project_id", "actor_id"],
            ["project_members.project_id", "project_members.user_id"],
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint(
            "role IN ('engineer','contractor') AND (previous_role IS NULL OR previous_role IN ('engineer','contractor'))",
            name="ck_membership_event_roles",
        ),
        sa.CheckConstraint(
            "action IN ('added','reactivated','role_changed','deactivated')",
            name="ck_membership_event_action",
        ),
    )


def downgrade():
    op.drop_table("membership_events")
    op.drop_column("project_members", "version")
