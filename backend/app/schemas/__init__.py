"""Request and response models (Pydantic v2)."""

from __future__ import annotations

import uuid
from datetime import date, datetime

from pydantic import BaseModel, ConfigDict, Field

from app.workflow import AssignmentKind, DefectStatus


class AssignDefectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contractor_id: uuid.UUID
    due_date: date
    expected_version: int = Field(gt=0)


class AssignmentResult(BaseModel):
    assignment_id: uuid.UUID
    defect_id: uuid.UUID
    contractor_id: uuid.UUID
    assigned_by: uuid.UUID
    assigned_at: datetime
    due_date: date
    kind: AssignmentKind
    previous_assignment_id: uuid.UUID | None
    status: DefectStatus
    version: int


class AssignDefectResponse(BaseModel):
    success: bool = True
    data: AssignmentResult


class ContractorOption(BaseModel):
    user_id: uuid.UUID
    full_name: str
    email: str


class ContractorListResponse(BaseModel):
    success: bool = True
    data: list[ContractorOption]


class ProjectRef(BaseModel):
    id: uuid.UUID
    name: str


class AreaRef(BaseModel):
    id: uuid.UUID
    label: str


class AssignedDefectItem(BaseModel):
    defect_id: uuid.UUID
    reference_code: str
    description: str | None
    status: DefectStatus
    needs_action: bool
    action_label: str
    due_date: date
    assigned_at: datetime
    project: ProjectRef
    area: AreaRef


class DashboardCounts(BaseModel):
    total: int
    needs_action: int
    waiting_review: int
    closed: int


class AssignedDefectList(BaseModel):
    items: list[AssignedDefectItem]
    counts: DashboardCounts


class AssignedDefectListResponse(BaseModel):
    success: bool = True
    data: AssignedDefectList


class PhotoRef(BaseModel):
    id: uuid.UUID
    url: str
    uploaded_at: datetime


class RepairAttempt(BaseModel):
    submission_id: uuid.UUID
    attempt_no: int
    submitted_at: datetime
    decision: str | None
    reviewed_at: datetime | None
    photos: list[PhotoRef]


class HistoryEntry(BaseModel):
    sequence_no: int
    previous_status: str | None
    new_status: str
    actor_name: str
    changed_at: datetime


class AssignedDefectDetail(AssignedDefectItem):
    category: str | None
    version: int
    assigned_by_name: str
    original_photos: list[PhotoRef]
    repair_attempts: list[RepairAttempt]
    history: list[HistoryEntry]


class AssignedDefectDetailResponse(BaseModel):
    success: bool = True
    data: AssignedDefectDetail
