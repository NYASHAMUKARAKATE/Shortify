from pydantic import BaseModel


class Token(BaseModel):
    """Schema for returning an access token."""

    access_token: str
    token_type: str


class TokenPayload(BaseModel):
    """Schema for data encoded in the token."""

    sub: str | None = None
