#!/usr/bin/env bash
set -euo pipefail

BASE_URL="${BASE_URL:-http://127.0.0.1:8080}"

echo "==> Health"
curl -fsS "$BASE_URL/healthz" | jq .

echo "==> Readiness (Ollama on host)"
curl -fsS "$BASE_URL/readyz" | jq .

echo "==> Simple chat"
curl -fsS -X POST "$BASE_URL/chat" \
  -H 'Content-Type: application/json' \
  -d '{"message":"Say hello in one sentence","force_model":"auto"}' | jq .

echo "==> Complex / K8s"
curl -fsS -X POST "$BASE_URL/chat" \
  -H 'Content-Type: application/json' \
  -d '{"message":"Explain Kubernetes control plane components","force_model":"auto"}' | jq .

echo "==> Coding"
curl -fsS -X POST "$BASE_URL/chat" \
  -H 'Content-Type: application/json' \
  -d '{"message":"Write a Python function to retry HTTP GET with backoff","force_model":"auto"}' | jq .

echo "==> Force fast"
curl -fsS -X POST "$BASE_URL/chat" \
  -H 'Content-Type: application/json' \
  -d '{"message":"Debug this Kubernetes ingress TLS issue","force_model":"fast"}' | jq .

echo "==> Force complex"
curl -fsS -X POST "$BASE_URL/chat" \
  -H 'Content-Type: application/json' \
  -d '{"message":"Hi","force_model":"complex"}' | jq .

echo "==> Invalid empty message (expect 422)"
curl -sS -o /dev/null -w "%{http_code}\n" -X POST "$BASE_URL/chat" \
  -H 'Content-Type: application/json' \
  -d '{"message":"","force_model":"auto"}'

echo "==> Metrics sample"
curl -fsS "$BASE_URL/metrics" | head -n 20

echo "Done."