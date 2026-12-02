"""Model selection and serialized chat orchestration."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass

from app.classifier import ClassificationResult, resolve_route
from app.config import Settings
from app.ollama_client import OllamaClient, OllamaError
from app.schemas import ChatResponse, ForceModel

logger = logging.getLogger(__name__)

# Ensures only one Ollama generate runs at a time (8 GB unified memory).
_inference_lock = asyncio.Lock()


@dataclass
class Router:
    settings: Settings
    ollama: OllamaClient

    def model_for_route(self, route: ClassificationResult) -> str:
        if route.route == "complex":
            return self.settings.complex_model
        return self.settings.fast_model

    async def chat(self, message: str, force_model: ForceModel) -> ChatResponse:
        classification = resolve_route(message, force_model, self.settings)
        model_name = self.model_for_route(classification)
        logger.info(
            "route_selected",
            extra={
                "route": classification.route,
                "model": model_name,
                "reason": classification.reason,
            },
        )

        started = time.perf_counter()
        async with _inference_lock:
            try:
                response_text = await self.ollama.generate(
                    model=model_name,
                    prompt=message,
                )
            except OllamaError as exc:
                logger.exception("ollama_generate_failed")
                raise exc

        elapsed = time.perf_counter() - started
        return ChatResponse(
            model=model_name,
            route=classification.route,
            reason=classification.reason,
            response=response_text,
            latency_seconds=round(elapsed, 3),
        )