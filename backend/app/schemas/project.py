from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

ProjectName = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=200,
    ),
]

ProjectStatus = Literal["active", "archived"]

ProjectRole = Literal["engineer", "contractor"]


class ProjectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: ProjectName


class ProjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    created_by: UUID
    created_at: datetime
    status: ProjectStatus


class ProjectMembershipResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    project_id: UUID
    user_id: UUID
    role: ProjectRole
    active: bool
    removed_at: datetime | None


class ProjectCreateResponse(BaseModel):
    project: ProjectResponse
    membership: ProjectMembershipResponse


class ProjectListItem(ProjectResponse):
    role: ProjectRole
