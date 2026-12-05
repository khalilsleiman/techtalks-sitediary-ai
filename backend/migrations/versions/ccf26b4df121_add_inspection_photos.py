"""Attach private inspection evidence to its parent defect."""

import sqlalchemy as sa
from alembic import op

revision = "ccf26b4df121"
down_revision = "b2a4d6c8e0f1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "photos",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "defect_id",
            sa.Uuid(),
            sa.ForeignKey("defects.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("submission_id", sa.Uuid()),
        sa.Column("storage_key", sa.Text(), unique=True, nullable=False),
        sa.Column("media_type", sa.Text(), nullable=False),
        sa.Column(
            "uploaded_by",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "uploaded_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("defect_id", "id", name="uq_photos_defect_id_id"),
        sa.CheckConstraint("btrim(storage_key) <> ''", name="ck_photos_storage_key"),
        sa.CheckConstraint("submission_id IS NULL", name="ck_photos_inspection_only"),
        sa.CheckConstraint(
            "media_type IN ('image/jpeg', 'image/png')", name="ck_photos_media_type"
        ),
    )
    op.create_index(
        "ix_photos_defect_submission", "photos", ["defect_id", "submission_id"]
    )


def downgrade() -> None:
    op.drop_table("photos")
