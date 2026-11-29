from datetime import datetime

from pydantic import BaseModel


class ClickResponse(BaseModel):
    id: str
    url_id: str
    ip_address: str | None
    user_agent: str | None
    referrer: str | None
    created_at: datetime

    model_config = {"from_attributes": True}
