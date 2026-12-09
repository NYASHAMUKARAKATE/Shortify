from unittest import mock

from fastapi import BackgroundTasks
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from shortify.api.redirects import dispatch_click_celery
from shortify.core.config import settings
from shortify.core.privacy import hash_ip, lookup_country
from shortify.models.click import Click
from shortify.models.url import URL
from shortify.models.user import User
from shortify.worker.celery_app import celery_app
from shortify.worker.tasks import persist_click, ping
from tests.conftest import TestingSessionLocal


def test_celery_app_configuration() -> None:
    assert celery_app.main == "shortify"
    assert celery_app.conf.broker_url == settings.celery_broker_url
    assert celery_app.conf.task_serializer == "json"
    assert "shortify.worker.tasks" in celery_app.conf.include


def test_ping_task_eager() -> None:
    celery_app.conf.task_always_eager = True
    try:
        result = ping.delay()
        assert result.get() == "pong"
    finally:
        celery_app.conf.task_always_eager = False


def test_dispatch_click_celery_publishes_task() -> None:
    with mock.patch("shortify.api.redirects.record_click_task.delay") as m_delay:
        bg = BackgroundTasks()
        dispatch_click_celery(bg, "abc123", "1.2.3.4", "Bot/1.0", "https://ref.com")
        m_delay.assert_called_once_with(
            "abc123", "1.2.3.4", "Bot/1.0", "https://ref.com"
        )


async def test_persist_click_and_missing_code(db_session: AsyncSession) -> None:
    user = User(email="worker@example.com", hashed_password="hashedpassword")
    db_session.add(user)
    await db_session.commit()
    await db_session.refresh(user)

    url = URL(
        original_url="https://example.com/worker",
        short_code="wrk123",
        user_id=user.id,
    )
    db_session.add(url)
    await db_session.commit()
    await db_session.refresh(url)

    await persist_click(
        "wrk123", "10.0.0.1", "WorkerTest/1.0", "https://x.com", TestingSessionLocal
    )
    await persist_click(
        "missing", "10.0.0.1", "WorkerTest/1.0", None, TestingSessionLocal
    )

    clicks = (
        (await db_session.execute(select(Click).where(Click.url_id == url.id)))
        .scalars()
        .all()
    )
    assert len(clicks) == 1
    assert clicks[0].ip_hash == hash_ip("10.0.0.1")
    assert clicks[0].ip_hash != "10.0.0.1"
    assert clicks[0].country == "LOCAL"
    assert clicks[0].user_agent == "WorkerTest/1.0"
    assert clicks[0].referrer == "https://x.com"


def test_privacy_hash_ip_and_lookup_country() -> None:
    assert hash_ip(None) is None
    hashed = hash_ip("8.8.8.8")
    assert hashed is not None
    assert len(hashed) == 64
    assert hashed == hash_ip("8.8.8.8")
    assert hashed != hash_ip("1.1.1.1")

    assert lookup_country(None) is None
    assert lookup_country("127.0.0.1") == "LOCAL"
    assert lookup_country("192.168.1.5") == "LOCAL"
    assert lookup_country("not-an-ip") == "UNKNOWN"
    public_country = lookup_country("8.8.8.8")
    assert public_country in {"US", "GB", "DE", "CA", "FR", "JP", "ZA", "AU"}
