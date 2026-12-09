from __future__ import annotations

from typing import TYPE_CHECKING, cast

from redis.asyncio import Redis, from_url

from shortify.core.config import settings

if TYPE_CHECKING:
    pass

# Global redis client instance
redis_client: Redis | None = None  # type: ignore[type-arg]

CACHE_PREFIX = "shortify:url:"
RATE_LIMIT_PREFIX = "shortify:rl:"


async def init_redis() -> None:
    """Initialize redis connection."""
    global redis_client
    if redis_client is None:
        redis_client = from_url(settings.redis_url, decode_responses=True)


async def close_redis() -> None:
    """Close redis connection."""
    global redis_client
    if redis_client is not None:
        await redis_client.aclose()  # type: ignore[attr-defined]
        redis_client = None


def get_redis() -> Redis:  # type: ignore[type-arg]
    """Dependency for getting the redis client."""
    if redis_client is None:
        raise RuntimeError("Redis not initialized")
    return redis_client


class CacheService:
    def __init__(self, client: Redis) -> None:  # type: ignore[type-arg]
        self.client = client

    async def get(self, key: str) -> str | None:
        """Get a value from cache."""
        result = await self.client.get(key)
        return cast(str | None, result)

    async def set(self, key: str, value: str, expire: int | None = None) -> None:
        """Set a value in cache with expiration."""
        ttl = expire if expire is not None else settings.cache_ttl_seconds
        await self.client.set(key, value, ex=ttl)

    async def delete(self, key: str) -> None:
        """Delete a value from cache."""
        await self.client.delete(key)

    # -- URL-specific helpers --

    async def cache_url(
        self, short_code: str, original_url: str, expire: int | None = None
    ) -> None:
        """Cache a short_code → original_url mapping."""
        await self.set(f"{CACHE_PREFIX}{short_code}", original_url, expire=expire)

    async def get_url(self, short_code: str) -> str | None:
        """Look up a cached URL by short_code."""
        return await self.get(f"{CACHE_PREFIX}{short_code}")

    async def invalidate_url(self, short_code: str) -> None:
        """Remove a cached URL entry."""
        await self.delete(f"{CACHE_PREFIX}{short_code}")

    # -- Rate limiting --

    async def check_rate_limit(self, identifier: str) -> tuple[bool, int]:
        """Sliding-window counter rate limit.

        Returns (allowed, remaining_requests).
        """
        key = f"{RATE_LIMIT_PREFIX}{identifier}"
        window = settings.rate_limit_window_seconds
        max_requests = settings.rate_limit_requests

        current = await self.client.get(key)
        count = int(current) if current else 0

        if count >= max_requests:
            return False, 0

        pipe = self.client.pipeline()
        pipe.incr(key)
        if count == 0:
            pipe.expire(key, window)
        await pipe.execute()

        return True, max_requests - count - 1


def get_cache() -> CacheService:
    """Dependency for getting the cache service."""
    return CacheService(get_redis())
