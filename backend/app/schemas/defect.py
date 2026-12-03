from datetime import datetime
from typing import Annotated, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Description = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=4000, pattern=r"^[^\x00]*$"
    ),
]


class DefectCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    area_id: UUID
    description: Description


class DefectEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_version: Annotated[int, Field(strict=True, gt=0)]
    area_id: UUID | None = None
    description: Description | None = None

    @model_validator(mode="after")
    def require_changes(self) -> Self:
        fields = self.model_fields_set - {"expected_version"}
        if not fields or any(getattr(self, field) is None for field in fields):
            raise ValueError(
                "Provide a description or a site area with a non-null value"
            )
        return self


class DefectDetails(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    reference_code: str
    project_id: UUID
    area_id: UUID
    created_by: UUID
    created_at: datetime
    description: str
    status: str
    version: int
