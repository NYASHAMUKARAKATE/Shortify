from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession


async def test_openapi_schema_and_docs(
    async_client: AsyncClient, db_session: AsyncSession
) -> None:
    schema_res = await async_client.get("/openapi.json")
    assert schema_res.status_code == 200
    spec = schema_res.json()

    tag_names = {t["name"] for t in spec["tags"]}
    assert {"Users", "Links", "Redirects", "Health"} <= tag_names

    schemas = spec["components"]["schemas"]
    assert "examples" in schemas["URLCreate"]
    assert "examples" in schemas["UserCreate"]
    assert "examples" in schemas["LinkStatsResponse"]

    docs_res = await async_client.get("/docs")
    assert docs_res.status_code == 200
    redoc_res = await async_client.get("/redoc")
    assert redoc_res.status_code == 200
