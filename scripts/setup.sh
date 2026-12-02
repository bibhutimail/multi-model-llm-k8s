#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "==> Python venv"
python3.12 -m venv .venv 2>/dev/null || python3 -m venv .venv
# shellcheck disable=SC1091
source .venv/bin/activate
pip install -U pip
pip install -r requirements.txt

echo "==> Ollama models (host native Metal)"
if command -v ollama >/dev/null 2>&1; then
  ollama pull qwen3:0.6b || true
  ollama pull qwen3:1.7b || true
else
  echo "WARN: ollama CLI not found; install from https://ollama.com"
fi

echo "==> Minikube (Docker driver, ~2 CPU / 2Gi)"
if command -v minikube >/dev/null 2>&1; then
  minikube start --driver=docker --cpus=2 --memory=2048 --kubernetes-version=stable || true
else
  echo "WARN: minikube not found"
fi

echo "Setup complete."