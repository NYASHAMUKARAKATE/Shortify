"""User schemas."""

from pydantic import BaseModel, ConfigDict, EmailStr


class UserCreate(BaseModel):
    """Schema for creating a user."""

    email: EmailStr
    password: str


class UserResponse(BaseModel):
    """Schema for responding with user details."""

    id: str
    email: EmailStr
    is_active: bool

    model_config = ConfigDict(from_attributes=True)
