"""Explainable rule-based prompt classification for model routing."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.config import RouteKind, Settings
from app.schemas import ForceModel

# Coding / infra / troubleshooting signals
_COMPLEX_KEYWORDS: tuple[str, ...] = (
    "kubernetes",
    "k8s",
    "docker",
    "helm",
    "terraform",
    "ansible",
    "prometheus",
    "grafana",
    "nginx",
    "envoy",
    "microservice",
    "architecture",
    "troubleshoot",
    "debug",
    "stack trace",
    "traceback",
    "error:",
    "exception",
    "segfault",
    "latency",
    "optimize",
    "refactor",
    "implement",
    "python",
    "golang",
    "typescript",
    "javascript",
    "bash",
    "shell script",
    "api design",
    "rest api",
    "fastapi",
    "sql",
    "postgres",
    "redis",
    "ci/cd",
    "pipeline",
    "deployment",
    "ingress",
    "pod ",
    " pods",
    "kubectl",
    "yaml",
    "manifest",
    "reason step",
    "step by step",
    "multi-step",
    "design pattern",
    "root cause",
)

_CODE_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"```"),
    re.compile(r"\bdef\s+\w+\s*\("),
    re.compile(r"\bclass\s+\w+"),
    re.compile(r"\bimport\s+\w+"),
    re.compile(r"\bfunc\s+\w+\s*\("),
    re.compile(r"#include\s*<"),
    re.compile(r"=>\s*\{"),
    re.compile(r";\s*$", re.MULTILINE),
)

_SIMPLE_HINTS: tuple[str, ...] = (
    "hello",
    "hi ",
    "thanks",
    "thank you",
    "what is",
    "define ",
    "summarize",
    "summary",
    "in short",
    "briefly",
    "faq",
)


@dataclass(frozen=True)
class ClassificationResult:
    route: RouteKind
    reason: str
    matched_rules: tuple[str, ...]


def classify_prompt(message: str, settings: Settings) -> ClassificationResult:
    """Classify a user message into fast vs complex routing."""
    text = message.strip()
    lowered = text.lower()
    matched: list[str] = []

    if len(text) >= settings.complex_min_chars:
        matched.append(f"prompt_length>={settings.complex_min_chars}")

    for kw in _COMPLEX_KEYWORDS:
        if kw in lowered:
            matched.append(f"keyword:{kw}")

    for pattern in _CODE_PATTERNS:
        if pattern.search(text):
            matched.append(f"code_pattern:{pattern.pattern}")
            break

    question_marks = text.count("?")
    if question_marks >= 2:
        matched.append("multiple_questions")

    if any(hint in lowered for hint in _SIMPLE_HINTS) and len(matched) == 0:
        if len(text) < 120:
            return ClassificationResult(
                route="fast",
                reason="Short general chat or simple FAQ",
                matched_rules=("simple_hint",),
            )

    if matched:
        top = ", ".join(matched[:4])
        suffix = "..." if len(matched) > 4 else ""
        return ClassificationResult(
            route="complex",
            reason=f"Complex technical request ({top}{suffix})",
            matched_rules=tuple(matched),
        )

    return ClassificationResult(
        route="fast",
        reason="Default simple chat routing",
        matched_rules=(),
    )


def resolve_route(
    message: str,
    force_model: ForceModel,
    settings: Settings,
) -> ClassificationResult:
    if force_model == "fast":
        return ClassificationResult(
            route="fast",
            reason="Manual override: force_model=fast",
            matched_rules=("force_fast",),
        )
    if force_model == "complex":
        return ClassificationResult(
            route="complex",
            reason="Manual override: force_model=complex",
            matched_rules=("force_complex",),
        )
    return classify_prompt(message, settings)