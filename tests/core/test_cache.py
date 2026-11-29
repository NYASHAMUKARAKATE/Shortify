import pytest
from fakeredis.aioredis import FakeRedis

from shortify.core.cache import CacheService


@pytest.fixture
async def fake_redis() -> FakeRedis:
    client = FakeRedis(decode_responses=True)
    yield client
    await client.aclose()


@pytest.fixture
def cache_service(fake_redis: FakeRedis) -> CacheService:
    return CacheService(fake_redis)


async def test_rate_limit_allows_requests(
    cache_service: CacheService,
) -> None:
    allowed, remaining = await cache_service.check_rate_limit("user:1")
    assert allowed is True
    assert remaining >= 0


async def test_rate_limit_decrements(
    cache_service: CacheService,
) -> None:
    _, rem1 = await cache_service.check_rate_limit("user:2")
    _, rem2 = await cache_service.check_rate_limit("user:2")
    assert rem2 == rem1 - 1


async def test_rate_limit_blocks_when_exceeded(
    cache_service: CacheService, fake_redis: FakeRedis
) -> None:
    key = "shortify:rl:user:3"
    # Simulate hitting the limit (default 60)
    await fake_redis.set(key, "60", ex=60)

    allowed, remaining = await cache_service.check_rate_limit("user:3")
    assert allowed is False
    assert remaining == 0


async def test_url_helpers(cache_service: CacheService) -> None:
    # cache_url / get_url / invalidate_url
    await cache_service.cache_url("abc123", "https://example.com")
    assert await cache_service.get_url("abc123") == "https://example.com"

    await cache_service.invalidate_url("abc123")
    assert await cache_service.get_url("abc123") is None
