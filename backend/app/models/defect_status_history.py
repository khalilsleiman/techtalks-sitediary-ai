import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    Text,
    UniqueConstraint,
    func,
    ForeignKeyConstraint,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

STATUSES = "('Draft', 'Approved', 'Assigned', 'Repair submitted', 'Rejected', 'Closed')"


class DefectStatusHistory(Base):
    __tablename__ = "defect_status_history"
    __table_args__ = (
        UniqueConstraint("defect_id", "sequence_no", name="uq_history_defect_sequence"),
                ForeignKeyConstraint(
            ["defect_id", "submission_id"],
            ["repair_submissions.defect_id", "repair_submissions.id"],
            name="fk_history_repair_submission",
            ondelete="RESTRICT",
        ),
        CheckConstraint("sequence_no > 0", name="ck_history_sequence_positive"),
        CheckConstraint(f"new_status IN {STATUSES}", name="ck_history_new_status"),
        CheckConstraint(
            f"previous_status IS NULL OR previous_status IN {STATUSES}",
            name="ck_history_previous_status",
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    defect_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("defects.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )

    sequence_no: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
    )

    previous_status: Mapped[str | None] = mapped_column(
        Text,
        nullable=True,
    )

    new_status: Mapped[str] = mapped_column(
        Text,
        nullable=False,
    )

    actor_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    submission_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        nullable=True,
    )