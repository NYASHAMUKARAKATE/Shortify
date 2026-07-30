from unittest import mock

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession


async def test_create_short_url(
    async_client: AsyncClient, db_session: AsyncSession
) -> None:
    # First register and login a user
    payload = {"email": "user@example.com", "password": "securepassword"}
    await async_client.post("/api/v1/users/register", json=payload)
    login_data = {"username": "user@example.com", "password": "securepassword"}
    login_res = await async_client.post("/api/v1/users/login", data=login_data)
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Create link
    link_payload = {"original_url": "https://www.google.com"}
    response = await async_client.post(
        "/api/v1/links", json=link_payload, headers=headers
    )

    assert response.status_code == 201
    data = response.json()
    assert data["original_url"] == "https://www.google.com/"
    assert "short_code" in data
    assert data["clicks"] == 0
    assert data["is_active"] is True


async def test_create_short_url_custom_alias(
    async_client: AsyncClient, db_session: AsyncSession
) -> None:
    # Login
    payload = {"email": "alias@example.com", "password": "securepassword"}
    await async_client.post("/api/v1/users/register", json=payload)
    login_data = {"username": "alias@example.com", "password": "securepassword"}
    login_res = await async_client.post("/api/v1/users/login", data=login_data)
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Create link with custom alias
    link_payload = {"original_url": "https://www.github.com", "short_code": "mygithub"}
    response = await async_client.post(
        "/api/v1/links", json=link_payload, headers=headers
    )

    assert response.status_code == 201
    data = response.json()
    assert data["short_code"] == "mygithub"

    # Try creating with the same custom alias
    response2 = await async_client.post(
        "/api/v1/links", json=link_payload, headers=headers
    )
    assert response2.status_code == 409
    assert response2.json()["detail"] == "Custom alias already exists."


async def test_create_short_url_invalid_url(
    async_client: AsyncClient, db_session: AsyncSession
) -> None:
    # Login
    payload = {"email": "invalidurl@example.com", "password": "securepassword"}
    await async_client.post("/api/v1/users/register", json=payload)
    login_data = {"username": "invalidurl@example.com", "password": "securepassword"}
    login_res = await async_client.post("/api/v1/users/login", data=login_data)
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    link_payload = {"original_url": "not-a-valid-url"}
    response = await async_client.post(
        "/api/v1/links", json=link_payload, headers=headers
    )
    assert response.status_code == 422


async def test_create_short_url_invalid_alias(
    async_client: AsyncClient, db_session: AsyncSession
) -> None:
    # Login
    payload = {"email": "invalidalias@example.com", "password": "securepassword"}
    await async_client.post("/api/v1/users/register", json=payload)
    login_data = {"username": "invalidalias@example.com", "password": "securepassword"}
    login_res = await async_client.post("/api/v1/users/login", data=login_data)
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    link_payload = {"original_url": "https://example.com", "short_code": "inv@lid!"}
    response = await async_client.post(
        "/api/v1/links", json=link_payload, headers=headers
    )
    assert response.status_code == 422


async def test_create_short_url_collision_fallback_failure(
    async_client: AsyncClient, db_session: AsyncSession
) -> None:
    # Login
    payload = {"email": "fallback@example.com", "password": "securepassword"}
    await async_client.post("/api/v1/users/register", json=payload)
    login_data = {"username": "fallback@example.com", "password": "securepassword"}
    login_res = await async_client.post("/api/v1/users/login", data=login_data)
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Pre-create a link to cause collision
    link_payload = {"original_url": "https://example.com", "short_code": "fixed"}
    await async_client.post("/api/v1/links", json=link_payload, headers=headers)

    # Force generate_short_code to always return "fixed"
    with mock.patch("shortify.api.v1.links.generate_short_code", return_value="fixed"):
        link_payload2 = {"original_url": "https://anotherexample.com"}
        response = await async_client.post(
            "/api/v1/links", json=link_payload2, headers=headers
        )
        assert response.status_code == 500
        assert response.json()["detail"] == "Could not generate a unique short code."


async def test_read_short_urls(
    async_client: AsyncClient, db_session: AsyncSession
) -> None:
    # Login
    payload = {"email": "reader@example.com", "password": "securepassword"}
    await async_client.post("/api/v1/users/register", json=payload)
    login_data = {"username": "reader@example.com", "password": "securepassword"}
    login_res = await async_client.post("/api/v1/users/login", data=login_data)
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Create 3 links
    for i in range(3):
        link_payload = {"original_url": f"https://example.com/{i}"}
        await async_client.post("/api/v1/links", json=link_payload, headers=headers)

    response = await async_client.get("/api/v1/links", headers=headers)
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 3

    # Test pagination
    response_paged = await async_client.get(
        "/api/v1/links?skip=1&limit=1", headers=headers
    )
    assert response_paged.status_code == 200
    assert len(response_paged.json()) == 1


async def test_delete_short_url(
    async_client: AsyncClient, db_session: AsyncSession
) -> None:
    # Login
    payload = {"email": "deleter@example.com", "password": "securepassword"}
    await async_client.post("/api/v1/users/register", json=payload)
    login_data = {"username": "deleter@example.com", "password": "securepassword"}
    login_res = await async_client.post("/api/v1/users/login", data=login_data)
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # Create a link
    link_payload = {"original_url": "https://example.com/delete_me"}
    create_res = await async_client.post(
        "/api/v1/links", json=link_payload, headers=headers
    )
    link_id = create_res.json()["id"]

    # Delete the link
    delete_res = await async_client.delete(f"/api/v1/links/{link_id}", headers=headers)
    assert delete_res.status_code == 204

    # Ensure it's not in the list (soft deleted)
    list_res = await async_client.get("/api/v1/links", headers=headers)
    assert len(list_res.json()) == 0

    # Try deleting it again (idempotent, soft deletes again if found).
    # Let's test deleting a non-existent link
    delete_non_existent_res = await async_client.delete(
        "/api/v1/links/invalid-id", headers=headers
    )
    assert delete_non_existent_res.status_code == 404
