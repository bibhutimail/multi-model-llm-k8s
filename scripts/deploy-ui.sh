#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

IMAGE="${UI_IMAGE:-llm-ui:local}"
MINIKUBE_PROFILE="${MINIKUBE_PROFILE:-llm-lab-cluster}"

echo "==> Build UI image (profile: $MINIKUBE_PROFILE)"
eval "$(minikube -p "$MINIKUBE_PROFILE" docker-env)"
docker build -f Dockerfile.ui -t "$IMAGE" .

echo "==> Apply UI manifests"
kubectl apply -f k8s/ui-deployment.yaml
kubectl apply -f k8s/ui-service.yaml

kubectl -n llm-lab rollout status deployment/llm-ui --timeout=120s
kubectl -n llm-lab get pods,svc -l app.kubernetes.io/name=multi-model-llm-ui

echo ""
echo "Open UI: kubectl -n llm-lab port-forward svc/llm-ui 8501:8501"
echo "Then visit http://127.0.0.1:8501"