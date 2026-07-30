from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import RedirectResponse
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from shortify.core.database import get_db_session
from shortify.models.url import URL

router = APIRouter(tags=["Redirects"])


async def track_click(db: AsyncSession, url: URL) -> None:
    """Mock click tracking (to be replaced by Celery/Redis)."""
    # For now, just increment the database counter
    url.clicks += 1
    db.add(url)
    await db.commit()


async def check_cache(short_code: str) -> str | None:
    """Mock cache check (to be replaced by Redis)."""
    return None


@router.get("/{short_code}", summary="Redirect to original URL")
async def redirect_to_url(
    short_code: str, db: AsyncSession = Depends(get_db_session)
) -> RedirectResponse:
    """Redirect a short code to its original URL."""
    # 1. Check cache (mocked)
    cached_url = await check_cache(short_code)
    if cached_url:
        return RedirectResponse(
            url=cached_url, status_code=status.HTTP_307_TEMPORARY_REDIRECT
        )

    # 2. Lookup in DB
    stmt = select(URL).where(URL.short_code == short_code, URL.is_active.is_(True))
    result = await db.execute(stmt)
    db_url = result.scalars().first()

    if not db_url:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="URL not found"
        )

    # 3. Track click (mocked)
    await track_click(db, db_url)

    # 4. Redirect
    return RedirectResponse(
        url=db_url.original_url, status_code=status.HTTP_307_TEMPORARY_REDIRECT
    )
