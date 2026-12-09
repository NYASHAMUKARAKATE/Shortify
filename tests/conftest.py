from collections.abc import AsyncGenerator

import pytest
from fakeredis.aioredis import FakeRedis
from fastapi import BackgroundTasks
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from shortify.api.redirects import get_click_dispatcher
from shortify.core.cache import CacheService, get_cache
from shortify.core.database import get_db_session, get_session_factory
from shortify.main import app
from shortify.models.base import Base
from shortify.worker.tasks import persist_click

# Use in-memory SQLite for testing
TEST_DATABASE_URL = "sqlite+aiosqlite:///:memory:"

engine = create_async_engine(TEST_DATABASE_URL, echo=False)
TestingSessionLocal = async_sessionmaker(
    engine, class_=AsyncSession, expire_on_commit=False
)


@pytest.fixture(scope="function")
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    async with TestingSessionLocal() as session:
        yield session

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)


@pytest.fixture(scope="function")
async def fake_redis() -> AsyncGenerator[FakeRedis, None]:
    client: FakeRedis = FakeRedis(decode_responses=True)
    yield client
    await client.aclose()


@pytest.fixture(scope="function")
async def async_client(
    db_session: AsyncSession, fake_redis: FakeRedis
) -> AsyncGenerator[AsyncClient, None]:
    async def override_get_db_session() -> AsyncGenerator[AsyncSession, None]:
        yield db_session

    def override_get_cache() -> CacheService:
        return CacheService(fake_redis)

    def test_click_dispatcher(
        background_tasks: BackgroundTasks,
        short_code: str,
        ip_address: str | None,
        user_agent: str | None,
        referrer: str | None,
    ) -> None:
        background_tasks.add_task(
            persist_click,
            short_code,
            ip_address,
            user_agent,
            referrer,
            TestingSessionLocal,
        )

    app.dependency_overrides[get_db_session] = override_get_db_session
    app.dependency_overrides[get_session_factory] = lambda: TestingSessionLocal
    app.dependency_overrides[get_cache] = override_get_cache
    app.dependency_overrides[get_click_dispatcher] = lambda: test_click_dispatcher

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client

    app.dependency_overrides.clear()
