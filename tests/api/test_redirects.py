from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession


async def test_redirect_valid_short_code(
    async_client: AsyncClient, db_session: AsyncSession
) -> None:
    # 1. Login to create a link
    payload = {"email": "redirect@example.com", "password": "securepassword"}
    await async_client.post("/api/v1/users/register", json=payload)
    login_data = {"username": "redirect@example.com", "password": "securepassword"}
    login_res = await async_client.post("/api/v1/users/login", data=login_data)
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Create link
    link_payload = {"original_url": "https://www.google.com"}
    create_res = await async_client.post(
        "/api/v1/links", json=link_payload, headers=headers
    )
    short_code = create_res.json()["short_code"]

    # 3. Test redirect (expect status 307)
    # AsyncClient does NOT follow redirects by default
    redirect_res = await async_client.get(f"/{short_code}")

    assert redirect_res.status_code == 307
    assert redirect_res.headers["location"] == "https://www.google.com/"

    # 4. Verify click count incremented
    # Wait, the click count is on the URL object. Let's check the API again.
    list_res = await async_client.get("/api/v1/links", headers=headers)
    links = list_res.json()
    assert len(links) == 1
    assert links[0]["clicks"] == 1


async def test_redirect_invalid_short_code(
    async_client: AsyncClient, db_session: AsyncSession
) -> None:
    redirect_res = await async_client.get("/invalid-code")
    assert redirect_res.status_code == 404
    assert redirect_res.json()["detail"] == "URL not found"


async def test_redirect_inactive_short_code(
    async_client: AsyncClient, db_session: AsyncSession
) -> None:
    # 1. Login
    payload = {"email": "inactive@example.com", "password": "securepassword"}
    await async_client.post("/api/v1/users/register", json=payload)
    login_data = {"username": "inactive@example.com", "password": "securepassword"}
    login_res = await async_client.post("/api/v1/users/login", data=login_data)
    token = login_res.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    # 2. Create link
    link_payload = {"original_url": "https://www.inactive.com"}
    create_res = await async_client.post(
        "/api/v1/links", json=link_payload, headers=headers
    )
    link_id = create_res.json()["id"]
    short_code = create_res.json()["short_code"]

    # 3. Soft delete it
    await async_client.delete(f"/api/v1/links/{link_id}", headers=headers)

    # 4. Try redirecting
    redirect_res = await async_client.get(f"/{short_code}")
    assert redirect_res.status_code == 404
