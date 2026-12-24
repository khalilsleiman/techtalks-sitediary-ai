from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

MAX_NOTES = 4000


class RepairForm(BaseModel):
    expected_version: int = Field(gt=0)
    notes: str | None = Field(default=None, max_length=MAX_NOTES)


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
    rejection_reason: str | None
    decision: str | None
    reviewed_at: datetime | None
    photo_ids: list[UUID]


class RepairReviewRequest(BaseModel):
    decision: Literal["Rejected", "Verified"]
    rejection_reason: str | None = Field(default=None, max_length=2000)
    expected_version: int = Field(gt=0)


class RepairReviewResult(BaseModel):
    submission_id: UUID
    defect_id: UUID
    attempt_no: int
    decision: str
    rejection_reason: str | None
    reviewed_by: UUID
    reviewed_at: datetime
    status: str
    version: int


class RepairReviewResponse(BaseModel):
    data: RepairReviewResult
