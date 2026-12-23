from uuid import UUID

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.services.workflow import ProjectRole


class AddMember(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: EmailStr
    role: ProjectRole


class RoleChange(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(strict=True, gt=0)
    role: ProjectRole


class DeactivateMember(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_version: int = Field(strict=True, gt=0)
    active: bool = Field(strict=True)


class MemberView(BaseModel):
    user_id: UUID
    full_name: str
    role: ProjectRole
    active: bool
    version: int
