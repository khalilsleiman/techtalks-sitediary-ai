from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel


class ProjectRef(BaseModel):
    id: UUID
    name: str


class AreaRef(BaseModel):
    id: UUID
    label: str


class AssignedDefect(BaseModel):
    defect_id: UUID
    reference_code: str
    description: str
    category: str | None
    status: str
    needs_action: bool
    action_label: str
    due_date: date
    assigned_at: datetime
    version: int
    project: ProjectRef
    area: AreaRef


class HistoryEntry(BaseModel):
    sequence_no: int
    previous_status: str | None
    new_status: str
    actor_name: str
    changed_at: datetime


class AssignedDefectDetail(AssignedDefect):
    history: list[HistoryEntry]
