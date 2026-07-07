from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from shortify.api.deps import get_current_user
from shortify.core.base62 import generate_short_code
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
) -> Any:
    """Create a new shortened URL for the authenticated user."""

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
    return db_url
