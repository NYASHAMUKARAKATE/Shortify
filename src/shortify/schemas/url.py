from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class URLCreate(BaseModel):
    """Schema for creating a new short URL."""

    original_url: HttpUrl
    short_code: str | None = Field(
        None,
        min_length=3,
        max_length=20,
        pattern=r"^[a-zA-Z0-9_-]+$",
        description=(
            "Custom alias for the URL. "
            "Must be alphanumeric, underscores, or hyphens."
        ),
    )
    expires_at: datetime | None = Field(
        None,
        description="Optional UTC expiration timestamp for the short link.",
    )

    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "original_url": "https://docs.python.org/3/",
                    "short_code": "pydocs",
                    "expires_at": "2027-01-01T00:00:00Z",
                }
            ]
        }
    )


class URLResponse(BaseModel):
    """Schema for returning a URL."""

    id: str
    original_url: HttpUrl
    short_code: str
    clicks: int
    is_active: bool
    expires_at: datetime | None = None
    created_at: datetime
    user_id: str

    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "examples": [
                {
                    "id": "c7b8c9d0-1234-4567-89ab-cdef01234567",
                    "original_url": "https://docs.python.org/3/",
                    "short_code": "pydocs",
                    "clicks": 42,
                    "is_active": True,
                    "expires_at": "2027-01-01T00:00:00Z",
                    "created_at": "2026-12-10T12:00:00Z",
                    "user_id": "550e8400-e29b-41d4-a716-446655440000",
                }
            ]
        },
    )
