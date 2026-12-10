from datetime import datetime
from typing import Literal

from pydantic import BaseModel

AnalyticsGroupBy = Literal["day", "week", "country", "referrer"]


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


class CountryCount(BaseModel):
    country: str | None
    count: int


class GroupedClickCount(BaseModel):
    key: str | None
    count: int


class LinkStatsResponse(BaseModel):
    url_id: str
    short_code: str
    original_url: str
    total_clicks: int
    clicks_by_day: list[DailyClickCount]
    top_referrers: list[ReferrerCount]
    top_countries: list[CountryCount] = []
    breakdown: list[GroupedClickCount] = []
    recent_clicks: list[ClickResponse]

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "url_id": "c7b8c9d0-1234-4567-89ab-cdef01234567",
                    "short_code": "pydocs",
                    "original_url": "https://docs.python.org/3/",
                    "total_clicks": 42,
                    "clicks_by_day": [{"date": "2026-12-10", "count": 42}],
                    "top_referrers": [
                        {"referrer": "https://news.ycombinator.com", "count": 20}
                    ],
                    "top_countries": [{"country": "US", "count": 25}],
                    "breakdown": [{"key": "US", "count": 25}],
                    "recent_clicks": [],
                }
            ]
        }
    }
