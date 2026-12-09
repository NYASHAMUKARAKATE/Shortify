import asyncio

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker
from sqlalchemy.future import select

from shortify.core.database import async_session_maker
from shortify.core.privacy import hash_ip, lookup_country
from shortify.models.click import Click
from shortify.models.url import URL
from shortify.worker.celery_app import celery_app


async def persist_click(
    short_code: str,
    ip_address: str | None,
    user_agent: str | None,
    referrer: str | None,
    session_factory: async_sessionmaker[AsyncSession] = async_session_maker,
) -> None:
    """Persist a click event and increment the URL click counter."""
    async with session_factory() as db:
        stmt = select(URL).where(URL.short_code == short_code, URL.is_active.is_(True))
        db_url = (await db.execute(stmt)).scalars().first()
        if not db_url:
            return

        click = Click(
            url_id=db_url.id,
            ip_hash=hash_ip(ip_address),
            country=lookup_country(ip_address),
            user_agent=user_agent,
            referrer=referrer,
        )
        db.add(click)
        db_url.clicks += 1
        db.add(db_url)
        await db.commit()


@celery_app.task(name="shortify.ping")
def ping() -> str:
    """Health/smoke task for Celery worker."""
    return "pong"


@celery_app.task(name="shortify.record_click")
def record_click_task(
    short_code: str,
    ip_address: str | None = None,
    user_agent: str | None = None,
    referrer: str | None = None,
) -> None:
    """Celery task to record a redirect click asynchronously."""
    asyncio.run(persist_click(short_code, ip_address, user_agent, referrer))
