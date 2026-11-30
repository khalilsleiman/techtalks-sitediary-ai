import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base  # TODO: change to the real location of Base


class DefectStatusHistory(Base):
    __tablename__ = "defect_status_history"
    __table_args__ = (
     
        UniqueConstraint("defect_id", "sequence_no", name="uq_history_defect_sequence"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    defect_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("defects.id", ondelete="RESTRICT"), index=True
    )
    sequence_no: Mapped[int] = mapped_column(Integer)
    previous_status: Mapped[str | None] = mapped_column(String(32))  
    new_status: Mapped[str] = mapped_column(String(32))
    actor_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    changed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    
    submission_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("repair_submissions.id", ondelete="RESTRICT")
    )
