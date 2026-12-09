from fakeredis.aioredis import FakeRedis
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession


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


async def test_link_stats_with_clicks(
    async_client: AsyncClient,
    db_session: AsyncSession,
    fake_redis: FakeRedis,
) -> None:
    headers = await _auth_headers(async_client, "stats1@example.com")
    create_res = await async_client.post(
        "/api/v1/links",
        json={"original_url": "https://example.com/stats"},
        headers=headers,
    )
    data = create_res.json()
    url_id = data["id"]
    short_code = data["short_code"]

    # Force DB-path redirects so click events are recorded
    await fake_redis.delete(f"shortify:url:{short_code}")
    await async_client.get(
        f"/{short_code}",
        headers={"Referer": "https://news.ycombinator.com", "User-Agent": "UA1"},
    )
    await fake_redis.delete(f"shortify:url:{short_code}")
    await async_client.get(
        f"/{short_code}",
        headers={"Referer": "https://news.ycombinator.com", "User-Agent": "UA2"},
    )
    await fake_redis.delete(f"shortify:url:{short_code}")
    await async_client.get(
        f"/{short_code}",
        headers={"Referer": "https://github.com", "User-Agent": "UA3"},
    )

    stats_res = await async_client.get(f"/api/v1/links/{url_id}/stats", headers=headers)
    assert stats_res.status_code == 200
    stats = stats_res.json()

    assert stats["url_id"] == url_id
    assert stats["short_code"] == short_code
    assert stats["original_url"] == "https://example.com/stats"
    assert stats["total_clicks"] == 3
    assert len(stats["clicks_by_day"]) == 1
    assert stats["clicks_by_day"][0]["count"] == 3
    assert stats["top_referrers"][0]["referrer"] == "https://news.ycombinator.com"
    assert stats["top_referrers"][0]["count"] == 2
    assert len(stats["recent_clicks"]) == 3


async def test_link_stats_empty(
    async_client: AsyncClient, db_session: AsyncSession
) -> None:
    headers = await _auth_headers(async_client, "stats2@example.com")
    create_res = await async_client.post(
        "/api/v1/links",
        json={"original_url": "https://example.com/empty"},
        headers=headers,
    )
    url_id = create_res.json()["id"]

    stats_res = await async_client.get(f"/api/v1/links/{url_id}/stats", headers=headers)
    assert stats_res.status_code == 200
    stats = stats_res.json()
    assert stats["total_clicks"] == 0
    assert stats["clicks_by_day"] == []
    assert stats["top_referrers"] == []
    assert stats["recent_clicks"] == []


async def test_link_stats_forbidden_for_other_user(
    async_client: AsyncClient, db_session: AsyncSession
) -> None:
    owner_headers = await _auth_headers(async_client, "owner@example.com")
    other_headers = await _auth_headers(async_client, "other@example.com")

    create_res = await async_client.post(
        "/api/v1/links",
        json={"original_url": "https://example.com/private"},
        headers=owner_headers,
    )
    url_id = create_res.json()["id"]

    res = await async_client.get(f"/api/v1/links/{url_id}/stats", headers=other_headers)
    assert res.status_code == 404


async def test_link_stats_unauthorized(
    async_client: AsyncClient, db_session: AsyncSession
) -> None:
    res = await async_client.get("/api/v1/links/some-id/stats")
    assert res.status_code == 401
