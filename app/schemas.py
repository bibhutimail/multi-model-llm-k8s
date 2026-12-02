"""Pydantic request/response models."""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

ForceModel = Literal["auto", "fast", "complex"]
RouteKind = Literal["fast", "complex"]


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=32_000)
    force_model: ForceModel = "auto"


class ChatResponse(BaseModel):
    model: str
    route: RouteKind
    reason: str
    response: str
    latency_seconds: float


class HealthResponse(BaseModel):
    status: str


class ReadyResponse(BaseModel):
    ready: bool
    ollama_reachable: bool
    detail: Optional[str] = None