from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.future import select

from shortify.api.deps import rate_limit
from shortify.core.cache import CacheService, get_cache
from shortify.core.config import settings
from shortify.core.database import get_db_session, get_session_factory
from shortify.models.click import Click
from shortify.models.url import URL

router = APIRouter(tags=["Redirects"])


def _error_response(
    request: Request, status_code: int, title: str, detail: str
) -> Response:
    """Return HTML or JSON error based on the Accept header."""
    accept = request.headers.get("accept", "").lower()
    if "text/html" in accept:
        html = (
            "<!DOCTYPE html><html><head><title>"
            f"{status_code} {title}"
            "</title></head><body>"
            f"<h1>{status_code} - {title}</h1><p>{detail}</p>"
            "</body></html>"
        )
        return HTMLResponse(content=html, status_code=status_code)
    return JSONResponse(content={"detail": detail}, status_code=status_code)


async def record_click_background(
    short_code: str,
    ip_address: str | None,
    user_agent: str | None,
    referrer: str | None,
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    """Persist a click event asynchronously in a fresh DB session."""
    async with session_factory() as db:
        stmt = select(URL).where(URL.short_code == short_code, URL.is_active.is_(True))
        db_url = (await db.execute(stmt)).scalars().first()
        if not db_url:
            return

        click = Click(
            url_id=db_url.id,
            ip_address=ip_address,
            user_agent=user_agent,
            referrer=referrer,
        )
        db.add(click)
        db_url.clicks += 1
        db.add(db_url)
        await db.commit()


@router.get("/{short_code}", summary="Redirect to original URL")
async def redirect_to_url(
    short_code: str,
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db_session),
    cache: CacheService = Depends(get_cache),
    session_factory: async_sessionmaker[AsyncSession] = Depends(get_session_factory),
    remaining: int = Depends(rate_limit),
) -> Response:
    """Redirect a short code to its original URL."""
    ip_address = request.client.host if request.client else None
    user_agent = request.headers.get("user-agent")
    referrer = request.headers.get("referer")
    rl_headers = {
        "X-RateLimit-Limit": str(settings.rate_limit_requests),
        "X-RateLimit-Remaining": str(remaining),
    }

    cached_url = await cache.get_url(short_code)
    if cached_url:
        background_tasks.add_task(
            record_click_background,
            short_code,
            ip_address,
            user_agent,
            referrer,
            session_factory,
        )
        return RedirectResponse(
            url=cached_url,
            status_code=status.HTTP_307_TEMPORARY_REDIRECT,
            headers=rl_headers,
        )

    stmt = select(URL).where(URL.short_code == short_code, URL.is_active.is_(True))
    result = await db.execute(stmt)
    db_url = result.scalars().first()

    if not db_url:
        return _error_response(
            request,
            status.HTTP_404_NOT_FOUND,
            "Link Not Found",
            "URL not found",
        )

    if db_url.expires_at is not None and db_url.expires_at <= datetime.utcnow():
        await cache.invalidate_url(short_code)
        return _error_response(
            request,
            status.HTTP_410_GONE,
            "Link Expired",
            "This short link has expired",
        )

    ttl: int | None = None
    if db_url.expires_at is not None:
        secs = int((db_url.expires_at - datetime.utcnow()).total_seconds())
        ttl = min(max(secs, 1), settings.cache_ttl_seconds)

    await cache.cache_url(short_code, db_url.original_url, expire=ttl)
    background_tasks.add_task(
        record_click_background,
        short_code,
        ip_address,
        user_agent,
        referrer,
        session_factory,
    )

    return RedirectResponse(
        url=db_url.original_url,
        status_code=status.HTTP_307_TEMPORARY_REDIRECT,
        headers=rl_headers,
    )
