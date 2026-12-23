"""Associate report evidence with a repair of the same defect."""

from alembic import op

revision = "f13c28d93e92"
down_revision = "eba50d31ac42"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("ck_photos_inspection_only", "photos", type_="check")
    op.create_foreign_key(
        "fk_photo_repair",
        "photos",
        "repair_submissions",
        ["defect_id", "submission_id"],
        ["defect_id", "id"],
        ondelete="RESTRICT",
    )


def downgrade():
    # Intentionally fail atomically if repair evidence already exists.
    op.create_check_constraint(
        "ck_photos_inspection_only", "photos", "submission_id IS NULL"
    )
    op.drop_constraint("fk_photo_repair", "photos", type_="foreignkey")
