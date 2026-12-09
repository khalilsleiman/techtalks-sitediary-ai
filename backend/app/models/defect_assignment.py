from datetime import date, datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class DefectAssignment(Base):
    """Contractor responsibility over time (TDD 3.2).

    Reassignment closes the open row (ended_at = handover time) and opens a new
    one; earlier rows are never edited otherwise, so they stay as the audit
    record of who was responsible and who handed the work over.
    """

    __tablename__ = "defect_assignments"
    __table_args__ = (
        # The defect, the contractor and the assigning engineer all belong to
        # the assignment's project.
        ForeignKeyConstraint(
            ["project_id", "defect_id"],
            ["defects.project_id", "defects.id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["project_id", "contractor_id"],
            ["project_members.project_id", "project_members.user_id"],
            ondelete="RESTRICT",
        ),
        ForeignKeyConstraint(
            ["project_id", "assigned_by"],
            ["project_members.project_id", "project_members.user_id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint("defect_id", "id", name="uq_defect_assignments_defect_id_id"),
        CheckConstraint(
            "ended_at IS NULL OR ended_at >= assigned_at",
            name="ck_defect_assignments_period",
        ),
        # At most one current assignment per defect.
        Index(
            "uq_defect_assignments_current",
            "defect_id",
            unique=True,
            postgresql_where=text("ended_at IS NULL"),
        ),
        Index("ix_defect_assignments_contractor_current", "contractor_id", "ended_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    project_id: Mapped[UUID] = mapped_column(
        ForeignKey("projects.id", ondelete="RESTRICT")
    )
    defect_id: Mapped[UUID]
    contractor_id: Mapped[UUID]
    assigned_by: Mapped[UUID]
    assigned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    due_date: Mapped[date] = mapped_column(Date)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
