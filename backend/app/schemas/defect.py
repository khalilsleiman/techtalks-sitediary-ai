from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationInfo,
    model_validator,
)

Description = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=4000, pattern=r"^[^\x00]*$"
    ),
]


class ApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    expected_version: Annotated[int, Field(strict=True, gt=0)]
    description: Description
    category: (
        Annotated[
            str,
            StringConstraints(
                strip_whitespace=True, min_length=1, pattern=r"^[^\x00]*$"
            ),
        ]
        | None
    ) = None


class ApprovedDefect(BaseModel):
    defect_id: UUID
    description: str
    category: str | None
    status: Literal["Approved"]
    version: int


class ApprovalResponse(BaseModel):
    success: Literal[True] = True
    data: ApprovedDefect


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
    def require_changes(self, info: ValidationInfo) -> Self:
        fields = self.model_fields_set - {"expected_version"}
        has_photos = (info.context or {}).get("has_photos", False)
        if any(getattr(self, field) is None for field in fields):
            raise ValueError("Description and site area cannot be null.")
        if not fields and not has_photos:
            raise ValueError(
                "Provide a description, site area, or inspection photograph."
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
    category: str | None = None
    status: str
    version: int


class InspectionPhotoDetails(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    defect_id: UUID
    media_type: str
    uploaded_at: datetime
    uploaded_by: UUID
