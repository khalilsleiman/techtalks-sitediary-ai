from datetime import date, datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class AssignmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    contractor_id: UUID
    due_date: date
    expected_version: Annotated[int, Field(strict=True, gt=0)]


class AssignmentResult(BaseModel):
    assignment_id: UUID
    defect_id: UUID
    contractor_id: UUID
    assigned_by: UUID
    assigned_at: datetime
    due_date: date
    kind: Literal["initial", "reassignment"]
    previous_assignment_id: UUID | None
    status: Literal["Assigned", "Rejected"]
    version: int


class AssignmentResponse(BaseModel):
    success: Literal[True] = True
    data: AssignmentResult


class ContractorOption(BaseModel):
    user_id: UUID
    full_name: str
    email: str


class CurrentAssignment(BaseModel):
    contractor_name: str
    assigned_at: datetime
    due_date: date
