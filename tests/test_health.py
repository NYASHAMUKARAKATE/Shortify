from unittest import mock

from fakeredis.aioredis import FakeRedis
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from shortify.main import app, lifespan


async def test_health_check_ok(
    async_client: AsyncClient, db_session: AsyncSession
) -> None:
    res = await async_client.get("/health")
    assert res.status_code == 200
    assert res.json() == {"status": "ok", "database": "ok", "redis": "ok"}


async def test_health_check_redis_down(
    async_client: AsyncClient,
    db_session: AsyncSession,
    fake_redis: FakeRedis,
) -> None:
    with mock.patch.object(
        fake_redis, "ping", side_effect=ConnectionError("Redis down")
    ):
        res = await async_client.get("/health")

    assert res.status_code == 503
    assert res.json() == {
        "status": "degraded",
        "database": "ok",
        "redis": "error",
    }


async def test_health_check_db_down(
    async_client: AsyncClient, db_session: AsyncSession
) -> None:
    with mock.patch.object(db_session, "execute", side_effect=RuntimeError("DB down")):
        res = await async_client.get("/health")

    assert res.status_code == 503
    assert res.json() == {
        "status": "degraded",
        "database": "error",
        "redis": "ok",
    }


async def test_lifespan_initializes_and_closes_redis() -> None:
    with (
        mock.patch("shortify.main.init_redis") as mock_init,
        mock.patch("shortify.main.close_redis") as mock_close,
    ):
        async with lifespan(app):
            mock_init.assert_awaited_once()
            mock_close.assert_not_awaited()
        mock_close.assert_awaited_once()
