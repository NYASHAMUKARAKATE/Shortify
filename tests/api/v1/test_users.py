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


async def test_login_success(
    async_client: AsyncClient, db_session: AsyncSession
) -> None:
    # First register a user
    payload = {"email": "login@example.com", "password": "securepassword"}
    await async_client.post("/api/v1/users/register", json=payload)

    # Then login
    login_data = {"username": "login@example.com", "password": "securepassword"}
    response = await async_client.post("/api/v1/users/login", data=login_data)

    assert response.status_code == 200
    data = response.json()
    assert "access_token" in data
    assert data["token_type"] == "bearer"


async def test_login_incorrect_password(
    async_client: AsyncClient, db_session: AsyncSession
) -> None:
    payload = {"email": "wrongpwd@example.com", "password": "securepassword"}
    await async_client.post("/api/v1/users/register", json=payload)

    login_data = {"username": "wrongpwd@example.com", "password": "wrongpassword"}
    response = await async_client.post("/api/v1/users/login", data=login_data)

    assert response.status_code == 401
    assert response.json()["detail"] == "Incorrect email or password"


async def test_read_current_user(
    async_client: AsyncClient, db_session: AsyncSession
) -> None:
    payload = {"email": "me@example.com", "password": "securepassword"}
    await async_client.post("/api/v1/users/register", json=payload)

    login_data = {"username": "me@example.com", "password": "securepassword"}
    login_response = await async_client.post("/api/v1/users/login", data=login_data)
    token = login_response.json()["access_token"]

    response = await async_client.get(
        "/api/v1/users/me", headers={"Authorization": f"Bearer {token}"}
    )

    assert response.status_code == 200
    data = response.json()
    assert data["email"] == "me@example.com"
    assert "id" in data


async def test_read_current_user_unauthorized(
    async_client: AsyncClient, db_session: AsyncSession
) -> None:
    response = await async_client.get("/api/v1/users/me")
    assert response.status_code == 401
    assert response.json()["detail"] == "Not authenticated"
