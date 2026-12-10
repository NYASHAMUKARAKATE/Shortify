import json
from unittest import mock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from shortify.core.logging import configure_logging
from shortify.main import app


async def test_unhandled_exception_returns_sanitized_500(
    async_client: AsyncClient,
    db_session: AsyncSession,
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging("INFO")

    await async_client.post(
        "/api/v1/users/register",
        json={"email": "err@example.com", "password": "securepassword"},
    )
    login_res = await async_client.post(
        "/api/v1/users/login",
        data={"username": "err@example.com", "password": "securepassword"},
    )
    token = login_res.json()["access_token"]

    transport = ASGITransport(app=app, raise_app_exceptions=False)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        with mock.patch(
            "shortify.api.v1.links.generate_short_code",
            side_effect=RuntimeError("sensitive internal DB detail"),
        ):
            res = await client.post(
                "/api/v1/links",
                json={"original_url": "https://example.com/boom"},
                headers={
                    "Authorization": f"Bearer {token}",
                    "X-Request-ID": "err-req-42",
                },
            )

    assert res.status_code == 500
    body = res.json()
    assert body["detail"] == "Internal server error"
    assert body["request_id"] == "err-req-42"
    assert "sensitive internal DB detail" not in res.text
    assert "Traceback" not in res.text

    lines = [
        line
        for line in capsys.readouterr().out.strip().splitlines()
        if line.startswith("{")
    ]
    assert any(
        json.loads(line).get("event") == "unhandled_exception"
        and json.loads(line).get("level") == "critical"
        and json.loads(line).get("request_id") == "err-req-42"
        for line in lines
    )
