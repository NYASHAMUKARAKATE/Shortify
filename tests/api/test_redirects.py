from fakeredis.aioredis import FakeRedis
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession


async def _create_user_and_login(
    async_client: AsyncClient, email: str
) -> dict[str, str]:
    """Helper to register, login, and return auth headers."""
    payload = {"email": email, "password": "securepassword"}
    await async_client.post("/api/v1/users/register", json=payload)
    login_data = {"username": email, "password": "securepassword"}
    login_res = await async_client.post("/api/v1/users/login", data=login_data)
    token = login_res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def test_redirect_cache_miss_then_hit(
    async_client: AsyncClient,
    db_session: AsyncSession,
    fake_redis: FakeRedis,
) -> None:
    headers = await _create_user_and_login(async_client, "cachemiss@example.com")

    # Create a link
    create_res = await async_client.post(
        "/api/v1/links",
        json={"original_url": "https://www.google.com"},
        headers=headers,
    )
    short_code = create_res.json()["short_code"]
    cache_key = f"shortify:url:{short_code}"

    # Cache should be empty before first redirect
    assert await fake_redis.get(cache_key) is None

    # First redirect — cache miss, should populate cache
    res1 = await async_client.get(f"/{short_code}")
    assert res1.status_code == 307
    assert res1.headers["location"] == "https://www.google.com/"

    # Cache should now be populated
    cached = await fake_redis.get(cache_key)
    assert cached == "https://www.google.com/"

    # Second redirect — cache hit
    res2 = await async_client.get(f"/{short_code}")
    assert res2.status_code == 307
    assert res2.headers["location"] == "https://www.google.com/"


async def test_redirect_cache_invalidation_on_delete(
    async_client: AsyncClient,
    db_session: AsyncSession,
    fake_redis: FakeRedis,
) -> None:
    headers = await _create_user_and_login(async_client, "cacheinv@example.com")

    # Create a link and trigger redirect to populate cache
    create_res = await async_client.post(
        "/api/v1/links",
        json={"original_url": "https://www.github.com"},
        headers=headers,
    )
    data = create_res.json()
    short_code = data["short_code"]
    link_id = data["id"]
    cache_key = f"shortify:url:{short_code}"

    await async_client.get(f"/{short_code}")
    assert await fake_redis.get(cache_key) is not None

    # Delete the link — cache should be invalidated
    del_res = await async_client.delete(f"/api/v1/links/{link_id}", headers=headers)
    assert del_res.status_code == 204
    assert await fake_redis.get(cache_key) is None

    # Redirect should now 404
    res = await async_client.get(f"/{short_code}")
    assert res.status_code == 404


async def test_redirect_invalid_short_code(
    async_client: AsyncClient, db_session: AsyncSession
) -> None:
    res = await async_client.get("/nonexistent")
    assert res.status_code == 404
    assert res.json()["detail"] == "URL not found"
