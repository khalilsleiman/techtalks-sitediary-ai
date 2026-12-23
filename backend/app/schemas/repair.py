from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class RepairSubmissionResult(BaseModel):
    submission_id: UUID
    defect_id: UUID
    attempt_no: int
    photo_ids: list[UUID]
    notes: str | None
    status: str
    version: int


class RepairSubmissionResponse(BaseModel):
    data: RepairSubmissionResult


class RepairAttempt(BaseModel):
    submission_id: UUID
    attempt_no: int
    submitted_at: datetime
    notes: str | None
    decision: str | None
    reviewed_at: datetime | None
    photo_ids: list[UUID]    