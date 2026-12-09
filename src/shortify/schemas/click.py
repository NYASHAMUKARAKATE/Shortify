from datetime import datetime

from pydantic import BaseModel


class ClickResponse(BaseModel):
    id: str
    url_id: str
    ip_hash: str | None
    country: str | None
    user_agent: str | None
    referrer: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class DailyClickCount(BaseModel):
    date: str
    count: int


class ReferrerCount(BaseModel):
    referrer: str | None
    count: int


class LinkStatsResponse(BaseModel):
    url_id: str
    short_code: str
    original_url: str
    total_clicks: int
    clicks_by_day: list[DailyClickCount]
    top_referrers: list[ReferrerCount]
    recent_clicks: list[ClickResponse]
