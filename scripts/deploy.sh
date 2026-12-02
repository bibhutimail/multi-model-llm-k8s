#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

IMAGE="${IMAGE:-llm-router:local}"
MINIKUBE_PROFILE="${MINIKUBE_PROFILE:-llm-lab-cluster}"

echo "==> Build image inside Minikube Docker daemon (profile: $MINIKUBE_PROFILE)"
eval "$(minikube -p "$MINIKUBE_PROFILE" docker-env)"
docker build -t "$IMAGE" .

echo "==> Apply Kubernetes manifests"
kubectl apply -f k8s/namespace.yaml
kubectl apply -f k8s/configmap.yaml
kubectl apply -f k8s/deployment.yaml
kubectl apply -f k8s/service.yaml

echo "==> Rollout status"
kubectl -n llm-lab rollout status deployment/llm-router --timeout=120s
kubectl -n llm-lab get pods,svc

echo ""
echo "Port-forward: kubectl -n llm-lab port-forward svc/llm-router 8080:8080"