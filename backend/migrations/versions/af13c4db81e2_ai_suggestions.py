"""Keep optional observations separate from official defect records."""

import sqlalchemy as sa
from alembic import op

revision = "af13c4db81e2"
down_revision = "e31c0a92b647"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "ai_suggestions",
        sa.Column("id", sa.Uuid, primary_key=True),
        sa.Column(
            "requested_by",
            sa.Uuid,
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("request_id", sa.Uuid, nullable=False),
        sa.Column("defect_id", sa.Uuid, nullable=False),
        sa.Column("photo_id", sa.Uuid, nullable=False),
        sa.Column("draft_version", sa.Integer, nullable=False),
        sa.Column("state", sa.Text, nullable=False),
        sa.Column("observations", sa.Text),
        sa.Column("suggested_category", sa.Text),
        sa.Column("draft_description", sa.Text),
        sa.Column("accepted_text", sa.Text),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["defect_id", "photo_id"],
            ["photos.defect_id", "photos.id"],
            ondelete="RESTRICT",
        ),
        sa.UniqueConstraint(
            "requested_by", "request_id", name="uq_ai_suggestion_request"
        ),
        sa.CheckConstraint(
            "state IN ('pending','ready','failed','accepted','rejected')",
            name="ck_ai_suggestion_state",
        ),
    )


def downgrade():
    op.drop_table("ai_suggestions")
