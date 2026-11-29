from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

# PostgreSQL text excludes U+0000. Strip surrounding whitespace before persistence.
LocationText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, pattern=r"^[^\x00]+$")]


class Result[T](BaseModel):
    success: Literal[True] = True
    data: T


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(StrictInput):
    email: str = Field(min_length=1, max_length=320)
    password: str = Field(min_length=1, max_length=512)


class Account(BaseModel):
    id: UUID
    full_name: str
    can_create_projects: bool


class ProjectCreate(StrictInput):
    name: LocationText


class Project(BaseModel):
    id: UUID
    name: str
    status: Literal["active", "archived"]
    created_by: UUID
    created_at: datetime
    role: Literal["engineer", "contractor"]


class AreaCreate(StrictInput):
    building: LocationText
    floor: LocationText | None = None
    room: LocationText | None = None
    grid_line: LocationText | None = None


class Area(AreaCreate):
    id: UUID
    project_id: UUID
    active: bool
    label: str


class ProjectDetail(Project):
    areas: list[Area]
