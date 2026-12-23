from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Photo(Base):
    __tablename__ = "photos"
    __table_args__ = (
        Index("ix_photos_defect_submission", "defect_id", "submission_id"),
        UniqueConstraint("defect_id", "id", name="uq_photos_defect_id_id"),
        CheckConstraint("btrim(storage_key) <> ''", name="ck_photos_storage_key"),
        ForeignKeyConstraint(
            ["defect_id", "submission_id"],
            ["repair_submissions.defect_id", "repair_submissions.id"],
            name="fk_photo_repair",
            ondelete="RESTRICT",
        ),
        CheckConstraint(
            "media_type IN ('image/jpeg', 'image/png')", name="ck_photos_media_type"
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    defect_id: Mapped[UUID] = mapped_column(
        ForeignKey("defects.id", ondelete="RESTRICT")
    )
    # Original inspection evidence has no repair submission.
    submission_id: Mapped[UUID | None]
    storage_key: Mapped[str] = mapped_column(Text, unique=True)
    media_type: Mapped[str] = mapped_column(Text)
    uploaded_by: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
