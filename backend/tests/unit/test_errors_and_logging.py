"""Tests for central error envelope and trace_id propagation."""

import httpx
import pytest

from app.core.errors import AppError
from app.main import create_app


@pytest.mark.asyncio
async def test_trace_id_propagated_and_structured_error_returned() -> None:
    app = create_app()

    @app.get("/api/v1/_test_error")
    async def trigger_error() -> None:
        raise AppError(code="bad_input", message="Invalid Marla value", status_code=400)

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        resp = await client.get("/api/v1/_test_error", headers={"X-Trace-ID": "trace-abc-123"})

    assert resp.status_code == 400
    assert resp.headers["X-Trace-ID"] == "trace-abc-123"
    body = resp.json()
    assert body["error"]["code"] == "bad_input"
    assert body["error"]["message"] == "Invalid Marla value"
    assert body["error"]["trace_id"] == "trace-abc-123"
