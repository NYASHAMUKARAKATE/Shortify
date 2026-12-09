from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import Depends, FastAPI, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from shortify.api.redirects import router as redirects_router
from shortify.api.router import api_router
from shortify.core.cache import CacheService, close_redis, get_cache, init_redis
from shortify.core.database import get_db_session


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Manage startup and shutdown resources."""
    await init_redis()
    yield
    await close_redis()


app = FastAPI(
    title="Shortify",
    description="Enterprise URL Shortener & Analytics Platform",
    version="0.1.0",
    lifespan=lifespan,
)


@app.get("/health", tags=["Health"])
async def health_check(
    db: AsyncSession = Depends(get_db_session),
    cache: CacheService = Depends(get_cache),
) -> Any:
    """Check database and Redis connectivity."""
    db_status = "ok"
    redis_status = "ok"

    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"

    try:
        await cache.client.ping()
    except Exception:
        redis_status = "error"

    if db_status != "ok" or redis_status != "ok":
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "degraded",
                "database": db_status,
                "redis": redis_status,
            },
        )

    return {"status": "ok", "database": db_status, "redis": redis_status}


app.include_router(api_router, prefix="/api/v1")
# Mount catch-all /{short_code} router last so fixed routes like /health match first
app.include_router(redirects_router)
