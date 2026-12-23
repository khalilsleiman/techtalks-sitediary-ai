from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class HistoryEventResponse(BaseModel):
    """One status change shown in the defect history."""

    sequence_no: int
    previous_status: str | None
    new_status: str
    actor_id: UUID
    actor_name: str
    changed_at: datetime
    attempt_no: int | None
    rejection_reason: str | None
    submission_id: UUID | None
