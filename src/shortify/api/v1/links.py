from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from shortify.api.deps import get_current_user
from shortify.core.base62 import generate_short_code
from shortify.core.cache import CacheService, get_cache
from shortify.core.database import get_db_session
from shortify.models.url import URL
from shortify.models.user import User
from shortify.schemas.url import URLCreate, URLResponse

router = APIRouter(prefix="/links", tags=["Links"])


@router.post(
    "",
    response_model=URLResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a short URL",
)
async def create_short_url(
    *,
    db: AsyncSession = Depends(get_db_session),
    url_in: URLCreate,
    current_user: User = Depends(get_current_user),
    cache: CacheService = Depends(get_cache),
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

    db_url = URL(
        original_url=str(url_in.original_url),
        short_code=short_code,
        user_id=current_user.id,
    )
    db.add(db_url)
    await db.commit()
    await db.refresh(db_url)

    # Warm the cache immediately
    await cache.cache_url(db_url.short_code, db_url.original_url)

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
