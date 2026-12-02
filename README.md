<<<<<<< HEAD
# multi-model-llm-k8s
=======
# Multi-Model LLM Kubernetes Router

End-to-end lab platform for an **Apple MacBook M2 (8 GB)** that exposes **one chat API** and automatically routes prompts to:

| Tier | Ollama model | Typical use |
|------|----------------|-------------|
| **General (fast)** | `qwen3:0.6b` | Short chat, FAQs, brief summaries |
| **Advanced (complex)** | `qwen3:1.7b` | Coding, Kubernetes/DevOps, troubleshooting, multi-step reasoning |

- **Inference** runs on the **macOS host** via **Ollama + Metal** (not inside the cluster).
- **Routing, API, metrics, and UI** run on **Minikube** (namespace `llm-lab`).
- **Only one Ollama generate** runs at a time to protect unified memory.

---

## Table of contents

1. [System architecture](#system-architecture)
2. [How a chat request works](#how-a-chat-request-works)
3. [General vs advanced model switching](#general-vs-advanced-model-switching)
4. [Project directory structure](#project-directory-structure)
5. [Application modules (`app/`)](#application-modules-app)
6. [Streamlit UI (`ui/`)](#streamlit-ui-ui)
7. [Prerequisites and host setup](#prerequisites-and-host-setup)
8. [Kubernetes infrastructure](#kubernetes-infrastructure)
9. [Build, deploy, and access](#build-deploy-and-access)
10. [API reference](#api-reference)
11. [Configuration](#configuration)
12. [Testing and observability](#testing-and-observability)
13. [Troubleshooting](#troubleshooting)
14. [Cleanup](#cleanup)

---

## System architecture

End-to-end flow: **UI or client → Kubernetes (`llm-lab`) → intelligent router → Ollama on the Mac → Qwen3 model (general or advanced) → answer back to the user.**

![End-to-end architecture: UI, Kubernetes router, and Ollama models](docs/images/end-to-end-architecture.png)

| Step | Flow |
|------|------|
| 1 | User opens **Streamlit** via port-forward `8501`, or calls the API on `8080` (curl/scripts). |
| 2 | **llm-ui** pod (optional) sends `POST /chat` to **Service llm-router** inside the cluster. |
| 3 | **llm-router** pod classifies the prompt (`fast` vs `complex`), picks **`qwen3:0.6b`** or **`qwen3:1.7b`**, and calls Ollama once under an **inference lock**. |
| 4 | **Ollama** on the macOS host runs the chosen model with **Metal**; response returns through the router with `model`, `route`, `reason`, and `latency_seconds`. |

**Diagram source (Mermaid):** [`docs/images/end-to-end-architecture.mmd`](docs/images/end-to-end-architecture.mmd)  
**Regenerate PNG:**

```bash
cd docs/images
npx -y @mermaid-js/mermaid-cli -i end-to-end-architecture.mmd -o end-to-end-architecture.png -b white -w 1600
```

| Layer | What runs where | Why |
|--------|-----------------|-----|
| **Host** | Ollama, both Qwen3 models | Metal GPU is not available to Minikube pods |
| **Cluster** | FastAPI router, optional Streamlit UI | Single entry API, routing, probes, Prometheus metrics |
| **Network** | `http://host.minikube.internal:11434` | Minikube DNS name for the Mac from inside a pod |

**Memory safety (8 GB unified):**

- `asyncio.Lock` in `app/router.py` — serializes all Ollama calls (never two models loaded for concurrent generates).
- `OLLAMA_KEEP_ALIVE=0` — unload weights after each request when possible.
- `MAX_CONTEXT_TOKENS` / `MAX_OUTPUT_TOKENS` — bounded context and generation.
- `OLLAMA_THINK=false` — Qwen3 “thinking” tokens do not consume the visible answer budget.

---

## How a chat request works

```mermaid
sequenceDiagram
  participant C as Client or Streamlit UI
  participant F as FastAPI main.py
  participant R as Router
  participant CL as Classifier
  participant O as OllamaClient
  participant H as Ollama on macOS

  C->>F: POST /chat { message, force_model }
  F->>R: chat(message, force_model)
  R->>CL: resolve_route(...)
  alt force_model = fast
    CL-->>R: route=fast, reason=override
  else force_model = complex
    CL-->>R: route=complex, reason=override
  else force_model = auto
    CL-->>R: route=fast or complex + matched rules
  end
  R->>R: pick qwen3:0.6b or qwen3:1.7b
  R->>R: acquire inference lock
  R->>O: generate(model, prompt)
  O->>H: POST /api/generate think=false keep_alive=0
  H-->>O: response text
  O-->>R: answer string
  R->>R: release lock
  R-->>F: ChatResponse
  F-->>C: model, route, reason, response, latency_seconds
```

1. **Ingress to API** — Every client uses the same URL: `POST /chat` on the router Service (port **8080**).
2. **Classification** — `classifier.py` scores the prompt (unless `force_model` overrides).
3. **Model name** — `router.py` maps `fast` → `FAST_MODEL`, `complex` → `COMPLEX_MODEL` from ConfigMap/env.
4. **Serialized inference** — One request at a time talks to Ollama on the host.
5. **Transparent response** — JSON includes which model ran, why, and timing (no hidden routing).

---

## General vs advanced model switching

Switching is **not** two always-on services. It is **per-request model selection** on a **single Ollama instance** on the host.

### Models

| Route label | Env / ConfigMap | Ollama tag | Role |
|-------------|-----------------|------------|------|
| `fast` | `FAST_MODEL` | `qwen3:0.6b` | General chat, low latency, smallest footprint |
| `complex` | `COMPLEX_MODEL` | `qwen3:1.7b` | Advanced technical and reasoning workloads |

### Automatic routing (`force_model: "auto"`)

Implemented in `app/classifier.py` → `classify_prompt()`:

| Signal | Effect |
|--------|--------|
| **Keywords** | Substrings such as `kubernetes`, `docker`, `debug`, `python`, `terraform`, `ingress`, `kubectl`, … → **complex** |
| **Code patterns** | Fenced blocks, `def …(`, `import …`, `class …`, etc. → **complex** |
| **Long prompt** | Length ≥ `COMPLEX_MIN_CHARS` (default **400**) → **complex** |
| **Multiple questions** | Two or more `?` in the message → **complex** |
| **Simple hints** | Short text with hello/thanks/summarize and no complex signals → **fast** |
| **Default** | No rule matched → **fast** |

The API always returns a human-readable **`reason`** (and matched rules are reflected in that string).

### Manual override

| `force_model` | Behavior |
|---------------|----------|
| `auto` | Rules above |
| `fast` | Always `qwen3:0.6b`, even for “Explain Kubernetes…” |
| `complex` | Always `qwen3:1.7b`, even for “Hi” |

### What switching does *not* do

- It does **not** run both models at once (global lock + one generate).
- It does **not** embed Ollama in a pod (Metal stays on the host).
- It does **not** use a second LLM for routing (v1 is explainable **rules only**).

```mermaid
sequenceDiagram
  participant U as User prompt
  participant CL as Classifier
  participant O as Ollama host

  U->>CL: force_model?
  Note over CL: fast / complex → skip rules
  CL->>CL: keywords, code, length, ?
  alt route fast
    CL->>O: generate qwen3:0.6b only
  else route complex
    CL->>O: generate qwen3:1.7b only
  end
  Note over O: Other model may load on next request<br/>previous unloaded when keep_alive=0
```

---

## Project directory structure

```
Multi-Model-LLM-K8S/
├── app/                      # FastAPI router application (Python package)
│   ├── __init__.py           # Package version
│   ├── main.py               # HTTP routes, metrics, lifespan
│   ├── router.py             # Orchestration + inference lock
│   ├── classifier.py         # Rule-based fast/complex routing
│   ├── ollama_client.py      # Async Ollama HTTP client
│   ├── config.py             # Environment / Settings dataclass
│   └── schemas.py            # Pydantic request/response models
├── ui/
│   └── app.py                # Streamlit chat front-end
├── docs/
│   └── images/
│       ├── end-to-end-architecture.mmd   # Mermaid source
│       └── end-to-end-architecture.png     # Rendered architecture image
├── tests/
│   ├── test_classifier.py    # Routing unit tests
│   ├── test_api.py           # FastAPI tests (mocked Ollama)
│   └── test_ollama_client.py # think flag, empty response handling
├── k8s/                      # Kubernetes manifests (see infra section)
│   ├── namespace.yaml
│   ├── configmap.yaml
│   ├── deployment.yaml
│   ├── service.yaml
│   ├── ui-deployment.yaml
│   └── ui-service.yaml
├── scripts/
│   ├── setup.sh              # venv, optional model pull, minikube hint
│   ├── deploy.sh             # Build router image + apply router manifests
│   ├── deploy-ui.sh          # Build UI image + apply UI manifests
│   ├── ui.sh                 # Run Streamlit locally
│   ├── test.sh               # curl integration tests against BASE_URL
│   └── cleanup.sh            # Delete llm-lab resources
├── Dockerfile                # ARM64 image for llm-router
├── Dockerfile.ui             # Streamlit image for llm-ui
├── requirements.txt          # Router + pytest dependencies
├── requirements-ui.txt       # Streamlit + requests
├── .dockerignore
├── .env.example              # Local env template
├── .gitignore
├── pytest.ini
├── Makefile                  # venv, test, run, deploy, port-forward targets
└── README.md
```

---

## Application modules (`app/`)

| Module | Responsibility |
|--------|----------------|
| **`config.py`** | Loads `Settings` from env: Ollama URL, model names, timeouts, token limits, `OLLAMA_THINK`, log level. Defaults use `host.minikube.internal` for in-cluster pods. |
| **`schemas.py`** | `ChatRequest`, `ChatResponse`, `HealthResponse`, `ReadyResponse`; validates `force_model` ∈ `auto\|fast\|complex`. |
| **`classifier.py`** | `classify_prompt()`, `resolve_route()`, `ClassificationResult` with `route`, `reason`, `matched_rules`. |
| **`ollama_client.py`** | `ping()` via `/api/tags`; `generate()` via `/api/generate` with `think`, `keep_alive`, `num_ctx`, `num_predict`. Raises `OllamaError` on failures or empty answers. |
| **`router.py`** | Maps classification → model name; **`asyncio.Lock`** around `generate()`; builds `ChatResponse` with latency. |
| **`main.py`** | FastAPI app: `POST /chat`, `GET /healthz`, `GET /readyz`, `GET /metrics`; Prometheus counters/histograms; request logging middleware. |

**Dependency flow:** `main.py` → `router.py` → (`classifier.py`, `ollama_client.py`) → `config.py` / `schemas.py`.

---

## Streamlit UI (`ui/`)

| File | Responsibility |
|------|----------------|
| **`ui/app.py`** | Chat history in `st.session_state`; sidebar for `ROUTER_API_URL` and `force_model`; calls `GET /readyz` and `POST /chat`; shows routing metadata in expanders. |

| Run mode | `ROUTER_API_URL` |
|----------|------------------|
| Local Streamlit (`make ui`) | `http://127.0.0.1:8080` (requires port-forward to router) |
| In-cluster UI (`llm-ui` pod) | `http://llm-router.llm-lab.svc.cluster.local:8080` |

---

## Prerequisites and host setup

**Hardware / OS:** Apple Silicon Mac (lab written for M2, 8 GB unified memory), macOS ARM64.

**Tools:**

| Tool | Purpose |
|------|---------|
| Docker Desktop | Minikube driver |
| Minikube | Local Kubernetes (`llm-lab-cluster` profile in lab runs) |
| kubectl | Apply manifests, port-forward, logs |
| Ollama (native) | Model runtime + Metal |
| Python 3.12+ (recommended) | Local dev; container images use 3.12 |
| curl, jq | `scripts/test.sh` |

### Ollama on the Mac (required)

```bash
# Install: https://ollama.com or brew install ollama
ollama pull qwen3:0.6b
ollama pull qwen3:1.7b
curl -s http://127.0.0.1:11434/api/tags | jq '.models[].name'
```

Do **not** deploy Ollama inside Kubernetes for this lab.

### Minikube profile (lab default)

```bash
minikube start -p llm-lab-cluster --driver=docker --cpus=2 --memory=2048
kubectl config current-context   # should be llm-lab-cluster
```

---

## Kubernetes infrastructure

All resources use namespace **`llm-lab`**. Images are built into the **Minikube Docker daemon** (`llm-router:local`, `llm-ui:local`), not pulled from a registry.

### Resource map

| File | Kind | Name | Purpose |
|------|------|------|---------|
| `k8s/namespace.yaml` | Namespace | `llm-lab` | Isolation for the lab |
| `k8s/configmap.yaml` | ConfigMap | `llm-router-config` | Router env: Ollama URL, models, limits, `OLLAMA_THINK` |
| `k8s/deployment.yaml` | Deployment | `llm-router` | 1× FastAPI pod, probes on `/healthz` & `/readyz` |
| `k8s/service.yaml` | Service | `llm-router` | ClusterIP **8080** → router pods |
| `k8s/ui-deployment.yaml` | Deployment | `llm-ui` | 1× Streamlit pod |
| `k8s/ui-service.yaml` | Service | `llm-ui` | ClusterIP **8501** → UI pods |

### Router pod (`llm-router`)

- **Image:** `llm-router:local` (from `Dockerfile`)
- **Env:** `envFrom` → `llm-router-config`
- **Resources:** requests 100m CPU / 128Mi RAM; limits 500m / 256Mi
- **Probes:**
  - **Liveness:** `GET /healthz` (process up)
  - **Readiness:** `GET /readyz` (Ollama reachable on host)
- **Egress:** HTTP to `host.minikube.internal:11434`

### UI pod (`llm-ui`)

- **Image:** `llm-ui:local` (from `Dockerfile.ui`)
- **Env:** `ROUTER_API_URL=http://llm-router.llm-lab.svc.cluster.local:8080`
- **Resources:** requests 50m / 128Mi; limits 300m / 256Mi
- **Probes:** Streamlit `/_stcore/health` on port **8501**

### Cluster diagram (logical)

```mermaid
graph LR
  subgraph llm_lab["Namespace llm-lab"]
    direction TB
    CM[ConfigMap]
    DR[Deployment llm-router]
    SR[Service :8080]
    DU[Deployment llm-ui]
    SU[Service :8501]
    CM --> DR
    DR --> SR
    DU --> SU
    DU -.->|Cluster DNS| SR
  end
  DR -->|host.minikube.internal:11434| OLL[Ollama host]
```

### Deploy and verify (infra commands)

```bash
export MINIKUBE_PROFILE=llm-lab-cluster
./scripts/deploy.sh          # router
./scripts/deploy-ui.sh       # optional UI

kubectl -n llm-lab get pods,svc,configmap
kubectl -n llm-lab describe pod -l app.kubernetes.io/name=multi-model-llm-router

# Ollama reachability from inside router pod
kubectl -n llm-lab exec deploy/llm-router -- \
  curl -sS -m 5 http://host.minikube.internal:11434/api/tags | head
```

### Access from your Mac (port-forward)

| Service | Command | Browser / API |
|---------|---------|---------------|
| Router | `kubectl -n llm-lab port-forward svc/llm-router 8080:8080` | `http://127.0.0.1:8080` |
| UI | `kubectl -n llm-lab port-forward svc/llm-ui 8501:8501` | `http://127.0.0.1:8501` |

Port-forward sessions stop when the terminal closes; restart as needed.

---

## Build, deploy, and access

### Router only

```bash
cd SourceCode/Multi-Model-LLM-K8S
chmod +x scripts/*.sh
./scripts/deploy.sh
kubectl -n llm-lab port-forward svc/llm-router 8080:8080
```

`deploy.sh` uses `MINIKUBE_PROFILE` (default **`llm-lab-cluster`**), builds with `minikube docker-env`, applies `k8s/*.yaml` for the router.

### Local FastAPI (no Kubernetes)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export OLLAMA_BASE_URL=http://127.0.0.1:11434
uvicorn app.main:app --host 127.0.0.1 --port 8080 --reload
make test
```

### Streamlit UI

**Option A — local (saves cluster RAM):**

```bash
# Terminal 1: port-forward router
kubectl -n llm-lab port-forward svc/llm-router 8080:8080

# Terminal 2
make venv-ui && make ui
# http://127.0.0.1:8501
```

**Option B — UI in cluster:**

```bash
./scripts/deploy-ui.sh
kubectl -n llm-lab port-forward svc/llm-ui 8501:8501
```

### Makefile shortcuts

| Target | Action |
|--------|--------|
| `make venv` | Router dependencies |
| `make venv-ui` | + Streamlit dependencies |
| `make test` | pytest |
| `make run` | Local uvicorn with reload |
| `make deploy` | `scripts/deploy.sh` |
| `make deploy-ui` | `scripts/deploy-ui.sh` |
| `make port-forward` | Router → localhost:8080 |
| `make port-forward-ui` | UI → localhost:8501 |
| `make cleanup` | `scripts/cleanup.sh` |

---

## API reference

### `POST /chat`

**Request:**

```json
{
  "message": "Explain Kubernetes architecture",
  "force_model": "auto"
}
```

**Response:**

```json
{
  "model": "qwen3:1.7b",
  "route": "complex",
  "reason": "Complex technical request (keyword:kubernetes)",
  "response": "...",
  "latency_seconds": 12.252
}
```

**Example:**

```bash
curl -s http://127.0.0.1:8080/chat \
  -H 'Content-Type: application/json' \
  -d '{"message":"Say hello","force_model":"auto"}' | jq .
```

### `GET /healthz`

Liveness — returns `{"status":"ok"}` if the process is up (does not check Ollama).

### `GET /readyz`

Readiness — pings Ollama `/api/tags`; `ready: false` if the host Ollama is down.

### `GET /metrics`

Prometheus text format (`llm_router_requests_total`, `llm_router_request_latency_seconds`, …).

### Integration test script

```bash
kubectl -n llm-lab port-forward svc/llm-router 8080:8080
BASE_URL=http://127.0.0.1:8080 ./scripts/test.sh
```

---

## Configuration

| Variable | Default (in-cluster) | Description |
|----------|----------------------|-------------|
| `OLLAMA_BASE_URL` | `http://host.minikube.internal:11434` | Host Ollama API |
| `FAST_MODEL` | `qwen3:0.6b` | General model |
| `COMPLEX_MODEL` | `qwen3:1.7b` | Advanced model |
| `OLLAMA_KEEP_ALIVE` | `0` | Unload model after generate |
| `OLLAMA_THINK` | `false` | Disable Qwen3 hidden thinking tokens |
| `MAX_CONTEXT_TOKENS` | `2048` | Ollama `num_ctx` |
| `MAX_OUTPUT_TOKENS` | `512` | Ollama `num_predict` |
| `COMPLEX_MIN_CHARS` | `400` | Auto-route length threshold |
| `HTTP_TIMEOUT_SECONDS` | `120` | Ollama client timeout |
| `LOG_LEVEL` | `INFO` | Python logging |
| `ROUTER_API_URL` | — (UI only) | Streamlit → router base URL |

Change cluster settings: edit `k8s/configmap.yaml`, `kubectl apply -f k8s/configmap.yaml`, `kubectl rollout restart -n llm-lab deployment/llm-router`.

Local template: `.env.example`.

---

## Testing and observability

| Layer | Command |
|-------|---------|
| Unit tests | `make test` or `pytest -q` |
| API / routing integration | `./scripts/test.sh` |
| Pod logs | `kubectl -n llm-lab logs -l app.kubernetes.io/name=multi-model-llm-router -f` |
| Metrics | Port-forward router, scrape `http://127.0.0.1:8080/metrics` |

Example Prometheus scrape (no stack installed by default):

```yaml
scrape_configs:
  - job_name: llm-router
    static_configs:
      - targets: ['host.docker.internal:8080']
    metrics_path: /metrics
```

---

## Troubleshooting

| Symptom | What to check |
|---------|----------------|
| `readyz` → `ollama_reachable: false` | Ollama running on Mac; from pod: `curl http://host.minikube.internal:11434/api/tags` |
| `502` on `/chat` | Missing model: `ollama pull qwen3:1.7b`; read pod logs |
| Empty `response` from 1.7b | Ensure `OLLAMA_THINK=false` in ConfigMap (thinking ate `num_predict`) |
| `GET /` → **404** | Normal — use `/chat`, not root |
| Port-forward dies | Restart `kubectl -n llm-lab port-forward svc/llm-router 8080:8080` |
| `ImagePullBackOff` | Rebuild inside Minikube: `eval $(minikube -p llm-lab-cluster docker-env)` && `docker build -t llm-router:local .` |
| Mac sluggish | One replica; avoid large models alongside Qwen3; keep `KEEP_ALIVE=0` |
| Wrong Minikube profile | `export MINIKUBE_PROFILE=llm-lab-cluster` in `deploy.sh` |

---

## Cleanup

```bash
./scripts/cleanup.sh
minikube stop -p llm-lab-cluster   # optional
```

Removes UI and router objects (and namespace if applied last in script).

---

## License

Internal lab project — adjust for your organization.
>>>>>>> 84e3a5d (initial commit)
