from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from shortify.api.deps import get_current_user, rate_limit
from shortify.core.base62 import generate_short_code
from shortify.core.cache import CacheService, get_cache
from shortify.core.config import settings
from shortify.core.database import get_db_session
from shortify.models.click import Click
from shortify.models.url import URL
from shortify.models.user import User
from shortify.schemas.click import (
    AnalyticsGroupBy,
    ClickResponse,
    CountryCount,
    DailyClickCount,
    GroupedClickCount,
    LinkStatsResponse,
    ReferrerCount,
)
from shortify.schemas.url import URLCreate, URLResponse

router = APIRouter(prefix="/links", tags=["Links"])


@router.post(
    "",
    response_model=URLResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a short URL",
    responses={
        409: {"description": "Custom alias already exists"},
        429: {"description": "Rate limit exceeded"},
    },
)
async def create_short_url(
    *,
    db: AsyncSession = Depends(get_db_session),
    url_in: URLCreate,
    current_user: User = Depends(get_current_user),
    cache: CacheService = Depends(get_cache),
    _: int = Depends(rate_limit),
) -> Any:
    """Create a new shortened URL and warm the cache."""

    short_code = url_in.short_code

    if short_code:
        # Check if custom alias is already taken
        stmt = select(URL).where(URL.short_code == short_code)
        result = await db.execute(stmt)
        if result.scalars().first():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Custom alias already exists.",
            )
    else:
        # Generate a unique short code
        max_attempts = 10
        for _ in range(max_attempts):
            short_code = generate_short_code()
            stmt = select(URL).where(URL.short_code == short_code)
            result = await db.execute(stmt)
            if not result.scalars().first():
                break
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Could not generate a unique short code.",
            )

    expires_at = url_in.expires_at
    if expires_at is not None and expires_at.tzinfo is not None:
        expires_at = expires_at.astimezone(timezone.utc).replace(tzinfo=None)

    db_url = URL(
        original_url=str(url_in.original_url),
        short_code=short_code,
        user_id=current_user.id,
        expires_at=expires_at,
    )
    db.add(db_url)
    await db.commit()
    await db.refresh(db_url)

    # Warm cache only if not already expired; cap TTL to expiration
    if db_url.expires_at is None:
        await cache.cache_url(db_url.short_code, db_url.original_url)
    else:
        remaining = int((db_url.expires_at - datetime.utcnow()).total_seconds())
        if remaining > 0:
            ttl = min(remaining, settings.cache_ttl_seconds)
            await cache.cache_url(db_url.short_code, db_url.original_url, expire=ttl)

    return db_url


@router.get(
    "",
    response_model=list[URLResponse],
    summary="Get all short URLs",
)
async def read_short_urls(
    *,
    db: AsyncSession = Depends(get_db_session),
    current_user: User = Depends(get_current_user),
    skip: int = 0,
    limit: int = 100,
) -> Any:
    """Retrieve all short URLs for the authenticated user."""
    stmt = (
        select(URL)
        .where(URL.user_id == current_user.id)
        .where(URL.is_active.is_(True))
        .offset(skip)
        .limit(limit)
    )
    result = await db.execute(stmt)
    urls = result.scalars().all()
    return urls


@router.delete(
    "/{url_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a short URL",
)
async def delete_short_url(
    *,
    db: AsyncSession = Depends(get_db_session),
    url_id: str,
    current_user: User = Depends(get_current_user),
    cache: CacheService = Depends(get_cache),
) -> None:
    """Soft delete a short URL and invalidate its cache."""
    stmt = select(URL).where(URL.id == url_id, URL.user_id == current_user.id)
    result = await db.execute(stmt)
    db_url = result.scalars().first()

    if not db_url:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="URL not found"
        )

    db_url.is_active = False
    db.add(db_url)
    await db.commit()

    # Invalidate cache
    await cache.invalidate_url(db_url.short_code)


async def _group_clicks(
    db: AsyncSession,
    url_id: str,
    group_expr: Any,
    since: datetime,
    order_by_key: bool = False,
    limit: int = 30,
) -> list[tuple[Any, int]]:
    """Aggregate clicks for a URL by the given SQL expression."""
    count_expr = func.count(Click.id).label("total")
    order_col = group_expr.desc() if order_by_key else count_expr.desc()
    stmt = (
        select(group_expr, count_expr)
        .where(Click.url_id == url_id, Click.created_at >= since)
        .group_by(group_expr)
        .order_by(order_col)
        .limit(limit)
    )
    rows = (await db.execute(stmt)).all()
    return [(row[0], int(row[1])) for row in rows]


@router.get(
    "/{url_id}/stats",
    response_model=LinkStatsResponse,
    summary="Get link analytics",
    responses={404: {"description": "URL not found"}},
)
async def read_link_stats(
    *,
    db: AsyncSession = Depends(get_db_session),
    url_id: str,
    current_user: User = Depends(get_current_user),
    group_by: AnalyticsGroupBy | None = Query(
        None, description="Group clicks by day, week, country, or referrer"
    ),
    days: int = Query(30, ge=1, le=365, description="Lookback window in days"),
) -> LinkStatsResponse:
    """Return click analytics for a short URL owned by the user."""
    stmt = select(URL).where(
        URL.id == url_id,
        URL.user_id == current_user.id,
        URL.is_active.is_(True),
    )
    result = await db.execute(stmt)
    db_url = result.scalars().first()

    if not db_url:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="URL not found"
        )

    since = datetime.utcnow() - timedelta(days=days)
    day_expr = func.date(Click.created_at)

    daily_rows = await _group_clicks(
        db, url_id, day_expr, since, order_by_key=True, limit=days
    )
    clicks_by_day = [
        DailyClickCount(date=str(day), count=total) for day, total in daily_rows
    ]

    ref_rows = await _group_clicks(db, url_id, Click.referrer, since, limit=10)
    top_referrers = [
        ReferrerCount(referrer=ref, count=total) for ref, total in ref_rows
    ]

    country_rows = await _group_clicks(db, url_id, Click.country, since, limit=10)
    top_countries = [
        CountryCount(country=country, count=total) for country, total in country_rows
    ]

    breakdown: list[GroupedClickCount] = []
    if group_by is not None:
        dialect = db.bind.dialect.name if db.bind else "postgresql"
        week_expr = (
            func.strftime("%Y-W%W", Click.created_at)
            if dialect == "sqlite"
            else func.to_char(Click.created_at, 'IYYY-"W"IW')
        )
        group_map: dict[str, tuple[Any, bool]] = {
            "day": (day_expr, True),
            "week": (week_expr, True),
            "country": (Click.country, False),
            "referrer": (Click.referrer, False),
        }
        expr, sort_by_key = group_map[group_by]
        grouped_rows = await _group_clicks(
            db, url_id, expr, since, order_by_key=sort_by_key, limit=50
        )
        breakdown = [
            GroupedClickCount(key=str(k) if k is not None else None, count=total)
            for k, total in grouped_rows
        ]

    recent_stmt = (
        select(Click)
        .where(Click.url_id == url_id)
        .order_by(Click.created_at.desc())
        .limit(20)
    )
    recent_rows = (await db.execute(recent_stmt)).scalars().all()
    recent_clicks = [ClickResponse.model_validate(c) for c in recent_rows]

    return LinkStatsResponse(
        url_id=db_url.id,
        short_code=db_url.short_code,
        original_url=db_url.original_url,
        total_clicks=db_url.clicks,
        clicks_by_day=clicks_by_day,
        top_referrers=top_referrers,
        top_countries=top_countries,
        breakdown=breakdown,
        recent_clicks=recent_clicks,
    )
