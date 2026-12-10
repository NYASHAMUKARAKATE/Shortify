from datetime import datetime, timedelta

from fakeredis.aioredis import FakeRedis
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from shortify.models.click import Click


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


async def test_link_stats_group_by_dimensions_and_days(
    async_client: AsyncClient, db_session: AsyncSession
) -> None:
    headers = await _auth_headers(async_client, "groupby@example.com")
    create_res = await async_client.post(
        "/api/v1/links",
        json={"original_url": "https://example.com/groupby"},
        headers=headers,
    )
    url_id = create_res.json()["id"]

    now = datetime.utcnow()
    old = now - timedelta(days=10)
    db_session.add_all(
        [
            Click(
                url_id=url_id,
                country="US",
                referrer="https://google.com",
                created_at=now,
            ),
            Click(
                url_id=url_id,
                country="US",
                referrer="https://google.com",
                created_at=now,
            ),
            Click(
                url_id=url_id,
                country="DE",
                referrer="https://github.com",
                created_at=old,
            ),
        ]
    )
    await db_session.commit()

    # Country grouping (30-day window includes all 3)
    res_country = await async_client.get(
        f"/api/v1/links/{url_id}/stats?group_by=country&days=30",
        headers=headers,
    )
    assert res_country.status_code == 200
    data_country = res_country.json()
    assert data_country["breakdown"] == [
        {"key": "US", "count": 2},
        {"key": "DE", "count": 1},
    ]
    assert data_country["top_countries"] == [
        {"country": "US", "count": 2},
        {"country": "DE", "count": 1},
    ]

    # Referrer grouping with 2-day window excludes the 10-day-old click
    res_ref = await async_client.get(
        f"/api/v1/links/{url_id}/stats?group_by=referrer&days=2",
        headers=headers,
    )
    assert res_ref.status_code == 200
    assert res_ref.json()["breakdown"] == [{"key": "https://google.com", "count": 2}]

    # Week and day grouping
    res_week = await async_client.get(
        f"/api/v1/links/{url_id}/stats?group_by=week&days=30",
        headers=headers,
    )
    assert res_week.status_code == 200
    assert sum(item["count"] for item in res_week.json()["breakdown"]) == 3

    res_day = await async_client.get(
        f"/api/v1/links/{url_id}/stats?group_by=day&days=30",
        headers=headers,
    )
    assert res_day.status_code == 200
    assert len(res_day.json()["breakdown"]) == 2

    # Invalid group_by returns 422
    res_bad = await async_client.get(
        f"/api/v1/links/{url_id}/stats?group_by=invalid", headers=headers
    )
    assert res_bad.status_code == 422
