"""Async HTTP client for the host Ollama API."""

from __future__ import annotations

import logging
from typing import Any, Optional

import httpx

from app.config import Settings

logger = logging.getLogger(__name__)


class OllamaError(Exception):
    """Raised when Ollama returns an error or the request fails."""


class OllamaClient:
    def __init__(
        self, settings: Settings, client: Optional[httpx.AsyncClient] = None
    ) -> None:
        self._settings = settings
        self._owns_client = client is None
        self._client = client or httpx.AsyncClient(
            base_url=settings.ollama_base_url,
            timeout=httpx.Timeout(settings.http_timeout_seconds),
        )

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()

    async def ping(self) -> bool:
        try:
            resp = await self._client.get("/api/tags")
            return resp.status_code == 200
        except httpx.HTTPError:
            logger.debug("ollama_ping_failed", exc_info=True)
            return False

    async def generate(self, model: str, prompt: str) -> str:
        payload: dict[str, Any] = {
            "model": model,
            "prompt": prompt,
            "stream": False,
            "think": self._settings.ollama_think,
            "keep_alive": self._settings.ollama_keep_alive,
            "options": {
                "num_ctx": self._settings.max_context_tokens,
                "num_predict": self._settings.max_output_tokens,
            },
        }
        try:
            resp = await self._client.post("/api/generate", json=payload)
        except httpx.HTTPError as exc:
            raise OllamaError(f"Ollama request failed: {exc}") from exc

        if resp.status_code != 200:
            raise OllamaError(
                f"Ollama returned {resp.status_code}: {resp.text[:500]}"
            )

        data = resp.json()
        text = data.get("response")
        if not isinstance(text, str):
            raise OllamaError("Ollama response missing 'response' field")

        cleaned = text.strip()
        if cleaned:
            return cleaned

        thinking = data.get("thinking")
        if isinstance(thinking, str) and thinking.strip():
            logger.warning(
                "ollama_empty_response_after_think_tokens model=%s think=%s",
                model,
                self._settings.ollama_think,
            )
            raise OllamaError(
                "Model returned empty response (token budget likely used by "
                "thinking). Set OLLAMA_THINK=false or raise MAX_OUTPUT_TOKENS."
            )

        raise OllamaError("Ollama returned an empty response")