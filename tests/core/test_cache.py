import pytest
from fakeredis.aioredis import FakeRedis

from shortify.core.cache import CacheService


@pytest.fixture
async def fake_redis() -> FakeRedis:
    # return a mock async redis instance
    client = FakeRedis(decode_responses=True)
    yield client
    await client.aclose()


@pytest.fixture
def cache_service(fake_redis: FakeRedis) -> CacheService:
    return CacheService(fake_redis)


async def test_cache_set_and_get(cache_service: CacheService) -> None:
    # Set value
    await cache_service.set("test_key", "test_value")

    # Get value
    value = await cache_service.get("test_key")
    assert value == "test_value"


async def test_cache_get_nonexistent(cache_service: CacheService) -> None:
    value = await cache_service.get("missing_key")
    assert value is None


async def test_cache_delete(cache_service: CacheService) -> None:
    await cache_service.set("to_delete", "value")
    await cache_service.delete("to_delete")

    value = await cache_service.get("to_delete")
    assert value is None


async def test_cache_expire(cache_service: CacheService, fake_redis: FakeRedis) -> None:
    await cache_service.set("expire_key", "value", expire=1)

    # Fakeredis handles TTL synchronously or with sleep?
    # We can just verify the TTL was set on the underlying client.
    ttl = await fake_redis.ttl("expire_key")
    assert ttl == 1
