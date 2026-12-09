from datetime import datetime, timedelta, timezone

from fakeredis.aioredis import FakeRedis
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from shortify.models.click import Click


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


async def test_cache_warmed_on_creation(
    async_client: AsyncClient,
    db_session: AsyncSession,
    fake_redis: FakeRedis,
) -> None:
    headers = await _create_user_and_login(async_client, "warm@example.com")

    create_res = await async_client.post(
        "/api/v1/links",
        json={"original_url": "https://www.google.com"},
        headers=headers,
    )
    short_code = create_res.json()["short_code"]
    cache_key = f"shortify:url:{short_code}"

    # Cache should be populated immediately after creation
    cached = await fake_redis.get(cache_key)
    assert cached == "https://www.google.com/"


async def test_redirect_serves_from_cache(
    async_client: AsyncClient,
    db_session: AsyncSession,
    fake_redis: FakeRedis,
) -> None:
    headers = await _create_user_and_login(async_client, "cachehit@example.com")

    create_res = await async_client.post(
        "/api/v1/links",
        json={"original_url": "https://www.example.com"},
        headers=headers,
    )
    short_code = create_res.json()["short_code"]

    # Redirect should serve from warmed cache
    res = await async_client.get(f"/{short_code}")
    assert res.status_code == 307
    assert res.headers["location"] == "https://www.example.com/"


async def test_cache_invalidation_on_delete(
    async_client: AsyncClient,
    db_session: AsyncSession,
    fake_redis: FakeRedis,
) -> None:
    headers = await _create_user_and_login(async_client, "cacheinv@example.com")

    create_res = await async_client.post(
        "/api/v1/links",
        json={"original_url": "https://www.github.com"},
        headers=headers,
    )
    data = create_res.json()
    short_code = data["short_code"]
    link_id = data["id"]
    cache_key = f"shortify:url:{short_code}"

    # Cache warmed on creation
    assert await fake_redis.get(cache_key) is not None

    # Delete — cache invalidated
    del_res = await async_client.delete(f"/api/v1/links/{link_id}", headers=headers)
    assert del_res.status_code == 204
    assert await fake_redis.get(cache_key) is None

    # Redirect should 404
    res = await async_client.get(f"/{short_code}")
    assert res.status_code == 404


async def test_cache_ttl_is_set(
    async_client: AsyncClient,
    db_session: AsyncSession,
    fake_redis: FakeRedis,
) -> None:
    headers = await _create_user_and_login(async_client, "ttl@example.com")

    create_res = await async_client.post(
        "/api/v1/links",
        json={"original_url": "https://www.python.org"},
        headers=headers,
    )
    short_code = create_res.json()["short_code"]
    cache_key = f"shortify:url:{short_code}"

    # TTL should be set (default 3600)
    ttl = await fake_redis.ttl(cache_key)
    assert ttl > 0


async def test_redirect_invalid_short_code(
    async_client: AsyncClient, db_session: AsyncSession
) -> None:
    res = await async_client.get("/nonexistent")
    assert res.status_code == 404
    assert res.json()["detail"] == "URL not found"


async def test_redirect_records_click_on_cache_miss(
    async_client: AsyncClient,
    db_session: AsyncSession,
    fake_redis: FakeRedis,
) -> None:
    headers = await _create_user_and_login(async_client, "clicks@example.com")

    create_res = await async_client.post(
        "/api/v1/links",
        json={"original_url": "https://www.clicktest.com"},
        headers=headers,
    )
    data = create_res.json()
    short_code = data["short_code"]
    url_id = data["id"]

    # Clear the warmed cache to force a DB hit
    await fake_redis.delete(f"shortify:url:{short_code}")

    # Redirect with custom user-agent
    res = await async_client.get(
        f"/{short_code}",
        headers={"User-Agent": "TestBot/1.0"},
    )
    assert res.status_code == 307

    # Verify a Click record was created
    result = await db_session.execute(select(Click).where(Click.url_id == url_id))
    clicks = result.scalars().all()
    assert len(clicks) == 1
    assert clicks[0].user_agent == "TestBot/1.0"


async def test_redirect_records_click_on_cache_hit(
    async_client: AsyncClient,
    db_session: AsyncSession,
    fake_redis: FakeRedis,
) -> None:
    headers = await _create_user_and_login(async_client, "cacheclicks@example.com")

    create_res = await async_client.post(
        "/api/v1/links",
        json={"original_url": "https://www.cacheclick.com"},
        headers=headers,
    )
    data = create_res.json()
    short_code = data["short_code"]
    url_id = data["id"]

    # Cache is warmed; redirect hits Redis directly
    assert await fake_redis.get(f"shortify:url:{short_code}") is not None
    res = await async_client.get(
        f"/{short_code}",
        headers={
            "User-Agent": "CacheBot/2.0",
            "Referer": "https://google.com",
        },
    )
    assert res.status_code == 307

    result = await db_session.execute(select(Click).where(Click.url_id == url_id))
    clicks = result.scalars().all()
    assert len(clicks) == 1
    assert clicks[0].user_agent == "CacheBot/2.0"
    assert clicks[0].referrer == "https://google.com"


async def test_redirect_not_found_html_accept_header(
    async_client: AsyncClient, db_session: AsyncSession
) -> None:
    res = await async_client.get(
        "/missing-code", headers={"Accept": "text/html,application/xhtml+xml"}
    )
    assert res.status_code == 404
    assert "text/html" in res.headers["content-type"]
    assert "404 - Link Not Found" in res.text


async def test_redirect_expired_link_returns_410_json_and_html(
    async_client: AsyncClient,
    db_session: AsyncSession,
    fake_redis: FakeRedis,
) -> None:
    headers = await _create_user_and_login(async_client, "expired@example.com")
    past = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()

    create_res = await async_client.post(
        "/api/v1/links",
        json={"original_url": "https://www.expired.com", "expires_at": past},
        headers=headers,
    )
    assert create_res.status_code == 201
    short_code = create_res.json()["short_code"]

    # Should NOT be warmed in cache
    assert await fake_redis.get(f"shortify:url:{short_code}") is None

    res_json = await async_client.get(f"/{short_code}")
    assert res_json.status_code == 410
    assert res_json.json()["detail"] == "This short link has expired"

    res_html = await async_client.get(f"/{short_code}", headers={"Accept": "text/html"})
    assert res_html.status_code == 410
    assert "text/html" in res_html.headers["content-type"]
    assert "410 - Link Expired" in res_html.text


async def test_redirect_future_expiration_caps_cache_ttl(
    async_client: AsyncClient,
    db_session: AsyncSession,
    fake_redis: FakeRedis,
) -> None:
    headers = await _create_user_and_login(async_client, "futureexp@example.com")
    future = (datetime.now(timezone.utc) + timedelta(seconds=120)).isoformat()

    create_res = await async_client.post(
        "/api/v1/links",
        json={"original_url": "https://www.future.com", "expires_at": future},
        headers=headers,
    )
    assert create_res.status_code == 201
    short_code = create_res.json()["short_code"]

    ttl = await fake_redis.ttl(f"shortify:url:{short_code}")
    assert 0 < ttl <= 120

    res = await async_client.get(f"/{short_code}")
    assert res.status_code == 307
    assert res.headers["location"] == "https://www.future.com/"
