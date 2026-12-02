"""API tests with mocked Ollama."""

from unittest.mock import AsyncMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.mark.asyncio
async def test_healthz():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/healthz")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


@pytest.mark.asyncio
async def test_readyz_when_ollama_down():
    with patch("app.main._ollama.ping", new=AsyncMock(return_value=False)):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.get("/readyz")
    assert resp.status_code == 200
    body = resp.json()
    assert body["ready"] is False
    assert body["ollama_reachable"] is False


@pytest.mark.asyncio
async def test_chat_success_mocked():
    with (
        patch("app.main._ollama.ping", new=AsyncMock(return_value=True)),
        patch(
            "app.main._ollama.generate",
            new=AsyncMock(return_value="Mocked answer"),
        ),
    ):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/chat",
                json={"message": "Explain kubectl rollout", "force_model": "auto"},
            )
    assert resp.status_code == 200
    data = resp.json()
    assert data["response"] == "Mocked answer"
    assert data["route"] == "complex"
    assert "model" in data
    assert data["latency_seconds"] >= 0


@pytest.mark.asyncio
async def test_chat_force_fast():
    with patch(
        "app.main._ollama.generate",
        new=AsyncMock(return_value="Fast path"),
    ):
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            resp = await client.post(
                "/chat",
                json={
                    "message": "Design a Kubernetes cluster",
                    "force_model": "fast",
                },
            )
    assert resp.status_code == 200
    assert resp.json()["route"] == "fast"


@pytest.mark.asyncio
async def test_chat_invalid_empty_message():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.post("/chat", json={"message": "", "force_model": "auto"})
    assert resp.status_code == 422


@pytest.mark.asyncio
async def test_metrics_endpoint():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/metrics")
    assert resp.status_code == 200
    assert "llm_router_requests_total" in resp.text