import json
import uuid

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from shortify.core.logging import configure_logging, get_logger


def test_structured_json_log_output(capsys: pytest.CaptureFixture[str]) -> None:
    configure_logging("INFO")
    log = get_logger("shortify.test")
    log.info("test_event", user_id="u-123")

    captured = capsys.readouterr().out.strip().splitlines()
    assert captured
    record = json.loads(captured[-1])
    assert record["event"] == "test_event"
    assert record["user_id"] == "u-123"
    assert record["level"] == "info"
    assert "timestamp" in record


async def test_request_generates_correlation_id(
    async_client: AsyncClient, db_session: AsyncSession
) -> None:
    res = await async_client.get("/health")
    assert res.status_code == 200
    request_id = res.headers.get("x-request-id")
    assert request_id is not None
    uuid.UUID(request_id)


async def test_request_preserves_incoming_correlation_id(
    async_client: AsyncClient,
    db_session: AsyncSession,
    capsys: pytest.CaptureFixture[str],
) -> None:
    configure_logging("INFO")
    res = await async_client.get("/health", headers={"X-Request-ID": "corr-abc-999"})
    assert res.status_code == 200
    assert res.headers["x-request-id"] == "corr-abc-999"

    lines = [
        line
        for line in capsys.readouterr().out.strip().splitlines()
        if line.startswith("{")
    ]
    assert any(
        json.loads(line).get("request_id") == "corr-abc-999"
        and json.loads(line).get("event") == "request_completed"
        for line in lines
    )
