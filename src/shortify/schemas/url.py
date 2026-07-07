from datetime import datetime

from pydantic import BaseModel, HttpUrl


class URLCreate(BaseModel):
    """Schema for creating a new short URL."""

    original_url: HttpUrl
    # Optional custom alias
    short_code: str | None = None


class URLResponse(BaseModel):
    """Schema for returning a URL."""

    id: str
    original_url: HttpUrl
    short_code: str
    clicks: int
    is_active: bool
    created_at: datetime
    user_id: str

    model_config = {"from_attributes": True}
