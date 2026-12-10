"""User schemas."""

from pydantic import BaseModel, ConfigDict, EmailStr


class UserCreate(BaseModel):
    """Schema for creating a user."""

    email: EmailStr
    password: str

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "email": "creator@example.com",
                    "password": "strong-password-123",
                }
            ]
        }
    )


class UserResponse(BaseModel):
    """Schema for responding with user details."""

    id: str
    email: EmailStr
    is_active: bool

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "examples": [
                {
                    "id": "550e8400-e29b-41d4-a716-446655440000",
                    "email": "creator@example.com",
                    "is_active": True,
                }
            ]
        },
    )
