from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    Sequence,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

reference_numbers = Sequence("defect_reference_seq", metadata=Base.metadata)


class Defect(Base):
    __tablename__ = "defects"
    __table_args__ = (
        ForeignKeyConstraint(
            ["project_id", "area_id"],
            ["site_areas.project_id", "site_areas.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["project_id", "created_by"],
            ["project_members.project_id", "project_members.user_id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("project_id", "id", name="uq_defects_project_id_id"),
        CheckConstraint(
            "length(btrim(description)) BETWEEN 1 AND 4000",
            name="ck_defect_description",
        ),
        CheckConstraint(
            "category IS NULL OR btrim(category) <> ''", name="ck_defect_category"
        ),
        CheckConstraint("version > 0", name="ck_defect_version"),
        CheckConstraint(
            "status IN ('Draft', 'Approved', 'Assigned', 'Repair submitted', 'Rejected', 'Closed')",
            name="ck_defect_status",
        ),
        Index("ix_defects_project_created", "project_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    reference_code: Mapped[str] = mapped_column(Text, unique=True)
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="RESTRICT")
    )
    area_id: Mapped[UUID]
    created_by: Mapped[UUID]
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    description: Mapped[str] = mapped_column(Text)
    category: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default="Draft")
    version: Mapped[int] = mapped_column(Integer, server_default=text("1"))
