#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

# shellcheck disable=SC1091
source .venv/bin/activate 2>/dev/null || true

export ROUTER_API_URL="${ROUTER_API_URL:-http://127.0.0.1:8080}"

echo "Streamlit UI → ROUTER_API_URL=$ROUTER_API_URL"
echo "Ensure router is reachable (kubectl port-forward svc/llm-router 8080:8080)"

exec streamlit run ui/app.py \
  --server.port=8501 \
  --browser.gatherUsageStats=false