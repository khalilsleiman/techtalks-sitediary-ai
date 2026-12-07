from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class AISuggestion(Base):
    __tablename__ = "ai_suggestions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["defect_id", "photo_id"],
            ["photos.defect_id", "photos.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("requested_by", "request_id", name="uq_ai_suggestion_request"),
        CheckConstraint(
            "state IN ('pending','ready','failed','accepted','rejected')",
            name="ck_ai_suggestion_state",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    requested_by: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    request_id: Mapped[UUID]
    defect_id: Mapped[UUID]
    photo_id: Mapped[UUID]
    draft_version: Mapped[int]
    state: Mapped[str] = mapped_column(Text)
    observations: Mapped[str | None] = mapped_column(Text)
    suggested_category: Mapped[str | None] = mapped_column(Text)
    draft_description: Mapped[str | None] = mapped_column(Text)
    accepted_text: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
