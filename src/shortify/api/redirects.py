from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from shortify.core.cache import CacheService, get_cache
from shortify.core.database import get_db_session
from shortify.models.click import Click
from shortify.models.url import URL

router = APIRouter(tags=["Redirects"])


async def record_click(db: AsyncSession, url: URL, request: Request) -> None:
    """Record a click event with request metadata."""
    click = Click(
        url_id=url.id,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
        referrer=request.headers.get("referer"),
    )
    db.add(click)
    url.clicks += 1
    db.add(url)
    await db.commit()


@router.get("/{short_code}", summary="Redirect to original URL")
async def redirect_to_url(
    short_code: str,
    request: Request,
    db: AsyncSession = Depends(get_db_session),
    cache: CacheService = Depends(get_cache),
) -> RedirectResponse:
    """Redirect a short code to its original URL."""
    # 1. Check cache
    cached_url = await cache.get_url(short_code)
    if cached_url:
        return RedirectResponse(
            url=cached_url,
            status_code=status.HTTP_307_TEMPORARY_REDIRECT,
        )

    # 2. DB fallback
    stmt = select(URL).where(URL.short_code == short_code, URL.is_active.is_(True))
    result = await db.execute(stmt)
    db_url = result.scalars().first()

    if not db_url:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="URL not found",
        )

    # 3. Populate cache
    await cache.cache_url(short_code, db_url.original_url)

    # 4. Record click event
    await record_click(db, db_url, request)

    # 5. Redirect
    return RedirectResponse(
        url=db_url.original_url,
        status_code=status.HTTP_307_TEMPORARY_REDIRECT,
    )
