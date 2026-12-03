from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, StringConstraints

LocationField = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=200,
    ),
]


class SiteAreaCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    building: LocationField
    floor: LocationField | None = None
    room: LocationField | None = None
    grid_line: LocationField | None = None


class SiteAreaResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    project_id: UUID
    building: str
    floor: str | None
    room: str | None
    grid_line: str | None
    active: bool
