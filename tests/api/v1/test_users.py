from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.future import select

from shortify.models.user import User


async def test_register_user_success(
    async_client: AsyncClient, db_session: AsyncSession
) -> None:
    payload = {"email": "test@example.com", "password": "securepassword"}
    response = await async_client.post("/api/v1/users/register", json=payload)

    assert response.status_code == 201
    data = response.json()
    assert data["email"] == payload["email"]
    assert "id" in data
    assert "password" not in data
    assert "hashed_password" not in data

    stmt = select(User).where(User.email == payload["email"])
    result = await db_session.execute(stmt)
    user = result.scalars().first()
    assert user is not None
    assert user.email == payload["email"]
    assert user.is_active is True


async def test_register_user_duplicate_email(
    async_client: AsyncClient, db_session: AsyncSession
) -> None:
    payload = {"email": "duplicate@example.com", "password": "securepassword"}
    response1 = await async_client.post("/api/v1/users/register", json=payload)
    assert response1.status_code == 201

    response2 = await async_client.post("/api/v1/users/register", json=payload)
    assert response2.status_code == 409
    assert response2.json()["detail"] == "A user with this email already exists."
