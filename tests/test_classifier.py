"""Unit tests for rule-based routing."""

from app.classifier import classify_prompt, resolve_route
from app.config import load_settings


def test_simple_greeting_routes_fast():
    settings = load_settings()
    result = classify_prompt("Hello, how are you?", settings)
    assert result.route == "fast"


def test_kubernetes_architecture_routes_complex():
    settings = load_settings()
    result = classify_prompt("Explain Kubernetes architecture for prod", settings)
    assert result.route == "complex"
    assert "kubernetes" in result.reason.lower() or "Complex" in result.reason


def test_code_block_routes_complex():
    settings = load_settings()
    msg = "Fix this:\n```python\ndef foo():\n    pass\n```"
    result = classify_prompt(msg, settings)
    assert result.route == "complex"


def test_force_fast_override():
    settings = load_settings()
    result = resolve_route(
        "Design a multi-region Kubernetes control plane",
        "fast",
        settings,
    )
    assert result.route == "fast"
    assert "force_model=fast" in result.reason


def test_force_complex_override():
    settings = load_settings()
    result = resolve_route("hi", "complex", settings)
    assert result.route == "complex"


def test_long_prompt_routes_complex():
    settings = load_settings()
    msg = "x" * (settings.complex_min_chars + 10)
    result = classify_prompt(msg, settings)
    assert result.route == "complex"