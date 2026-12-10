from collections.abc import Callable
from datetime import datetime

from fastapi import APIRouter, BackgroundTasks, Depends, Request, Response, status
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from shortify.api.deps import rate_limit
from shortify.core.cache import CacheService, get_cache
from shortify.core.config import settings
from shortify.core.database import get_db_session
from shortify.models.url import URL
from shortify.worker.tasks import record_click_task

router = APIRouter(tags=["Redirects"])

ClickDispatcher = Callable[
    [BackgroundTasks, str, str | None, str | None, str | None], None
]


def dispatch_click_celery(
    _background_tasks: BackgroundTasks,
    short_code: str,
    ip_address: str | None,
    user_agent: str | None,
    referrer: str | None,
) -> None:
    """Publish click event to Celery worker."""
    record_click_task.delay(short_code, ip_address, user_agent, referrer)


def get_click_dispatcher() -> ClickDispatcher:
    """Dependency returning the click-tracking dispatcher."""
    return dispatch_click_celery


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


@router.get(
    "/{short_code}",
    summary="Redirect to original URL",
    responses={
        307: {"description": "Temporary redirect to target URL"},
        404: {"description": "Short link not found"},
        410: {"description": "Short link has expired"},
        429: {"description": "Rate limit exceeded"},
    },
)
async def redirect_to_url(
    short_code: str,
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db_session),
    cache: CacheService = Depends(get_cache),
    dispatcher: ClickDispatcher = Depends(get_click_dispatcher),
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
        dispatcher(background_tasks, short_code, ip_address, user_agent, referrer)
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
    dispatcher(background_tasks, short_code, ip_address, user_agent, referrer)

    return RedirectResponse(
        url=db_url.original_url,
        status_code=status.HTTP_307_TEMPORARY_REDIRECT,
        headers=rl_headers,
    )
