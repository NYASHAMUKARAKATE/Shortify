from __future__ import annotations

from typing import TYPE_CHECKING, cast

from redis.asyncio import Redis, from_url

from shortify.core.config import settings

if TYPE_CHECKING:
    pass

# Global redis client instance
redis_client: Redis | None = None  # type: ignore[type-arg]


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

    async def set(self, key: str, value: str, expire: int = 3600) -> None:
        """Set a value in cache with expiration (default 1 hour)."""
        await self.client.set(key, value, ex=expire)

    async def delete(self, key: str) -> None:
        """Delete a value from cache."""
        await self.client.delete(key)


def get_cache() -> CacheService:
    """Dependency for getting the cache service."""
    return CacheService(get_redis())
