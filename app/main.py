"""FastAPI entrypoint: intelligent multi-model chat router."""

from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import PlainTextResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

from app.config import get_settings
from app.ollama_client import OllamaClient, OllamaError
from app.router import Router
from app.schemas import ChatRequest, ChatResponse, HealthResponse, ReadyResponse

logging.basicConfig(
    level=get_settings().log_level,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(__name__)

REQUESTS_TOTAL = Counter(
    "llm_router_requests_total",
    "Total HTTP /chat requests",
    ["model", "route", "status"],
)
REQUEST_LATENCY = Histogram(
    "llm_router_request_latency_seconds",
    "End-to-end /chat latency",
    ["model", "route"],
    buckets=(0.25, 0.5, 1, 2, 5, 10, 30, 60, 120),
)

_settings = get_settings()
_ollama = OllamaClient(_settings)
_router = Router(_settings, _ollama)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    logger.info(
        "starting_router ollama_base_url=%s fast=%s complex=%s",
        _settings.ollama_base_url,
        _settings.fast_model,
        _settings.complex_model,
    )
    yield
    await _ollama.aclose()


app = FastAPI(
    title="Multi-Model LLM Router",
    version="0.1.0",
    lifespan=lifespan,
)


@app.post("/chat", response_model=ChatResponse)
async def chat(body: ChatRequest) -> ChatResponse:
    started = time.perf_counter()
    try:
        result = await _router.chat(body.message, body.force_model)
    except OllamaError as exc:
        REQUESTS_TOTAL.labels(model="unknown", route="unknown", status="error").inc()
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        REQUESTS_TOTAL.labels(model="unknown", route="unknown", status="error").inc()
        logger.exception("chat_unhandled_error")
        raise HTTPException(status_code=500, detail="Internal server error") from exc

    REQUESTS_TOTAL.labels(
        model=result.model, route=result.route, status="success"
    ).inc()
    REQUEST_LATENCY.labels(model=result.model, route=result.route).observe(
        time.perf_counter() - started
    )
    return result


@app.get("/healthz", response_model=HealthResponse)
async def healthz() -> HealthResponse:
    return HealthResponse(status="ok")


@app.get("/readyz", response_model=ReadyResponse)
async def readyz() -> ReadyResponse:
    reachable = await _ollama.ping()
    if reachable:
        return ReadyResponse(ready=True, ollama_reachable=True, detail=None)
    return ReadyResponse(
        ready=False,
        ollama_reachable=False,
        detail="Ollama API not reachable; ensure Ollama is running on the host",
    )


@app.get("/metrics")
async def metrics() -> Response:
    return PlainTextResponse(
        generate_latest(),
        media_type=CONTENT_TYPE_LATEST,
    )


@app.middleware("http")
async def log_requests(request: Request, call_next):
    started = time.perf_counter()
    response = await call_next(request)
    logger.info(
        "%s %s -> %s (%.3fs)",
        request.method,
        request.url.path,
        response.status_code,
        time.perf_counter() - started,
    )
    return response