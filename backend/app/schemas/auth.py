from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)


class UserResponse(BaseModel):
    id: str
    email: str
    full_name: str
    is_active: bool
    can_create_projects: bool


class LoginResponse(BaseModel):
    user: UserResponse
