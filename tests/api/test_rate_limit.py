from fakeredis.aioredis import FakeRedis
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from shortify.core.config import settings


async def _auth_headers(async_client: AsyncClient, email: str) -> dict[str, str]:
    await async_client.post(
        "/api/v1/users/register",
        json={"email": email, "password": "securepassword"},
    )
    res = await async_client.post(
        "/api/v1/users/login",
        data={"username": email, "password": "securepassword"},
    )
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def test_create_link_rate_limit_headers_and_429(
    async_client: AsyncClient,
    db_session: AsyncSession,
    fake_redis: FakeRedis,
) -> None:
    headers = await _auth_headers(async_client, "rl1@example.com")

    res = await async_client.post(
        "/api/v1/links",
        json={"original_url": "https://example.com/rl1"},
        headers=headers,
    )
    assert res.status_code == 201
    assert res.headers["x-ratelimit-limit"] == str(settings.rate_limit_requests)
    assert int(res.headers["x-ratelimit-remaining"]) == settings.rate_limit_requests - 1

    # Simulate exhausted quota for client IP (127.0.0.1 in ASGITransport)
    await fake_redis.set(
        "shortify:rl:127.0.0.1", str(settings.rate_limit_requests), ex=60
    )

    blocked = await async_client.post(
        "/api/v1/links",
        json={"original_url": "https://example.com/rl2"},
        headers=headers,
    )
    assert blocked.status_code == 429
    assert blocked.json()["detail"] == "Rate limit exceeded"
    assert blocked.headers["x-ratelimit-remaining"] == "0"
    assert "retry-after" in blocked.headers


async def test_redirect_rate_limit_headers_and_429(
    async_client: AsyncClient,
    db_session: AsyncSession,
    fake_redis: FakeRedis,
) -> None:
    headers = await _auth_headers(async_client, "rl2@example.com")
    create_res = await async_client.post(
        "/api/v1/links",
        json={"original_url": "https://example.com/rl-redirect"},
        headers=headers,
    )
    short_code = create_res.json()["short_code"]

    res = await async_client.get(f"/{short_code}")
    assert res.status_code == 307
    assert res.headers["x-ratelimit-limit"] == str(settings.rate_limit_requests)
    assert int(res.headers["x-ratelimit-remaining"]) == settings.rate_limit_requests - 2

    await fake_redis.set(
        "shortify:rl:127.0.0.1", str(settings.rate_limit_requests), ex=60
    )
    blocked = await async_client.get(f"/{short_code}")
    assert blocked.status_code == 429
    assert blocked.headers["x-ratelimit-remaining"] == "0"
