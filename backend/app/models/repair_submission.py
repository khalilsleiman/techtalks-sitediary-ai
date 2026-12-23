from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class RepairSubmission(Base):
    """One numbered repair attempt and its single review decision (TDD 3.2).

    The decision, reviewer and review time are null while pending and are
    filled together exactly once.
    """

    __tablename__ = "repair_submissions"
    __table_args__ = (
        CheckConstraint(
            "(decision IS DISTINCT FROM 'Rejected' AND rejection_reason IS NULL) OR (decision IS NOT DISTINCT FROM 'Rejected' AND rejection_reason IS NOT NULL AND rejection_reason ~ '[^[:space:]]')",
            name="ck_repair_reason",
        ),
        # The attempt belongs to an assignment of the same defect.
        ForeignKeyConstraint(
            ["defect_id", "assignment_id"],
            ["defect_assignments.defect_id", "defect_assignments.id"],
            ondelete="RESTRICT",
        ),
        UniqueConstraint(
            "defect_id", "attempt_no", name="uq_repair_submissions_attempt"
        ),
        # Target for the composite photo / history FKs of later stories.
        UniqueConstraint("defect_id", "id", name="uq_repair_submissions_defect_id_id"),
        CheckConstraint(
            "attempt_no > 0", name="ck_repair_submissions_attempt_positive"
        ),
        CheckConstraint(
            "notes IS NULL OR length(notes) <= 4000",
            name="ck_repair_submissions_notes_length",
        ),
        CheckConstraint(
            "decision IS NULL OR decision IN ('Rejected', 'Verified')",
            name="ck_repair_submissions_decision",
        ),
        CheckConstraint(
            "(decision IS NULL AND reviewed_by IS NULL AND reviewed_at IS NULL)"
            " OR (decision IS NOT NULL AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL)",
            name="ck_repair_submissions_review_complete",
        ),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    defect_id: Mapped[UUID] = mapped_column(
        ForeignKey("defects.id", ondelete="RESTRICT")
    )
    assignment_id: Mapped[UUID]
    attempt_no: Mapped[int] = mapped_column(Integer)
        notes: Mapped[str | None] = mapped_column(Text)
    submitted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    rejection_reason: Mapped[str | None] = mapped_column(Text)
    decision: Mapped[str | None] = mapped_column(Text)
    reviewed_by: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT")
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
