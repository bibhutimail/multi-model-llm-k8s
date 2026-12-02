"""Ollama client behavior."""

import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.config import load_settings
from app.ollama_client import OllamaClient, OllamaError


@pytest.mark.asyncio
async def test_generate_sends_think_flag_disabled_by_default():
    settings = load_settings()
    mock_client = MagicMock()
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = {"response": "hello"}
    mock_client.post = AsyncMock(return_value=response)

    client = OllamaClient(settings, client=mock_client)
    await client.generate(settings.fast_model, "hi")

    _args, kwargs = mock_client.post.call_args
    payload = kwargs["json"]
    assert payload["think"] is False


@pytest.mark.asyncio
async def test_empty_response_raises():
    settings = load_settings()
    mock_client = MagicMock()
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = {"response": "", "thinking": "long chain"}
    mock_client.post = AsyncMock(return_value=response)

    client = OllamaClient(settings, client=mock_client)
    with pytest.raises(OllamaError):
        await client.generate(settings.complex_model, "complex prompt")