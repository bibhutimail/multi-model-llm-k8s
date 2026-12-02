"""Application configuration from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Literal, Optional

ForceModel = Literal["auto", "fast", "complex"]
RouteKind = Literal["fast", "complex"]


def _int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return int(raw)


def _float_env(name: str, default: float) -> float:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return float(raw)


def _bool_env(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


@dataclass(frozen=True)
class Settings:
    ollama_base_url: str
    fast_model: str
    complex_model: str
    http_timeout_seconds: float
    ollama_keep_alive: str
    max_context_tokens: int
    max_output_tokens: int
    ollama_think: bool
    complex_min_chars: int
    log_level: str
    service_name: str


def load_settings() -> Settings:
    return Settings(
        ollama_base_url=os.getenv(
            "OLLAMA_BASE_URL", "http://host.minikube.internal:11434"
        ).rstrip("/"),
        fast_model=os.getenv("FAST_MODEL", "qwen3:0.6b"),
        complex_model=os.getenv("COMPLEX_MODEL", "qwen3:1.7b"),
        http_timeout_seconds=_float_env("HTTP_TIMEOUT_SECONDS", 120.0),
        ollama_keep_alive=os.getenv("OLLAMA_KEEP_ALIVE", "0"),
        max_context_tokens=_int_env("MAX_CONTEXT_TOKENS", 2048),
        max_output_tokens=_int_env("MAX_OUTPUT_TOKENS", 512),
        ollama_think=_bool_env("OLLAMA_THINK", False),
        complex_min_chars=_int_env("COMPLEX_MIN_CHARS", 400),
        log_level=os.getenv("LOG_LEVEL", "INFO"),
        service_name=os.getenv("SERVICE_NAME", "llm-router"),
    )


_settings: Optional[Settings] = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = load_settings()
    return _settings


def reset_settings_for_tests() -> None:
    """Clear cached settings (tests only)."""
    global _settings
    _settings = None