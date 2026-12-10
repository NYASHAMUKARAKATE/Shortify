import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

import structlog
from fastapi import Depends, FastAPI, Request, Response, status
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from shortify.api.redirects import router as redirects_router
from shortify.api.router import api_router
from shortify.core.cache import CacheService, close_redis, get_cache, init_redis
from shortify.core.config import settings
from shortify.core.database import get_db_session
from shortify.core.logging import configure_logging, get_logger

configure_logging(settings.log_level)
logger = get_logger("shortify.api")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Manage startup and shutdown resources."""
    await init_redis()
    logger.info("app_startup")
    yield
    await close_redis()
    logger.info("app_shutdown")


OPENAPI_TAGS = [
    {
        "name": "Users",
        "description": "User registration, JWT login, and profile endpoints.",
    },
    {
        "name": "Links",
        "description": "Create, list, delete, and inspect short URL analytics.",
    },
    {
        "name": "Redirects",
        "description": "High-throughput short-code resolution and click tracking.",
    },
    {
        "name": "Health",
        "description": "Liveness and readiness probes for DB and Redis.",
    },
]

app = FastAPI(
    title=settings.project_name,
    summary="Enterprise URL Shortener & Analytics Platform",
    description=(
        "High-throughput async URL shortener built with FastAPI, PostgreSQL, "
        "Redis caching/rate-limiting, and Celery background click analytics."
    ),
    version=settings.app_version,
    openapi_tags=OPENAPI_TAGS,
    license_info={"name": "MIT"},
    lifespan=lifespan,
)


@app.middleware("http")
async def request_logging_middleware(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Bind a correlation ID to structlog context and log each request."""
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    request.state.request_id = request_id
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(request_id=request_id)

    start = time.perf_counter()
    try:
        response = await call_next(request)
        duration_ms = round((time.perf_counter() - start) * 1000, 2)
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "request_completed",
            method=request.method,
            path=request.url.path,
            status_code=response.status_code,
            duration_ms=duration_ms,
        )
        return response
    finally:
        structlog.contextvars.clear_contextvars()


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Catch unhandled exceptions, log critically, and return sanitized 500."""
    request_id = getattr(request.state, "request_id", None) or request.headers.get(
        "X-Request-ID"
    )
    logger.critical(
        "unhandled_exception",
        method=request.method,
        path=request.url.path,
        request_id=request_id,
        exc_info=exc,
    )
    content: dict[str, Any] = {"detail": "Internal server error"}
    if request_id:
        content["request_id"] = request_id
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content=content,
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
