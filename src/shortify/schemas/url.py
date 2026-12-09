from datetime import datetime

from pydantic import BaseModel, Field, HttpUrl


class URLCreate(BaseModel):
    """Schema for creating a new short URL."""

    original_url: HttpUrl
    # Optional custom alias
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
    expires_at: datetime | None = None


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

    model_config = {"from_attributes": True}
