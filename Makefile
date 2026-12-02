.PHONY: venv venv-ui test run ui deploy-ui port-forward port-forward-ui cleanup

venv:
	python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt

venv-ui:
	. .venv/bin/activate 2>/dev/null || $(MAKE) venv; pip install -r requirements-ui.txt

test:
	. .venv/bin/activate 2>/dev/null || true; pytest -q

run:
	uvicorn app.main:app --host 0.0.0.0 --port 8080 --reload

docker-build:
	eval $$(minikube docker-env) && docker build -t llm-router:local .

deploy:
	./scripts/deploy.sh

port-forward:
	kubectl -n llm-lab port-forward svc/llm-router 8080:8080

port-forward-ui:
	kubectl -n llm-lab port-forward svc/llm-ui 8501:8501

ui:
	./scripts/ui.sh

deploy-ui:
	./scripts/deploy-ui.sh

cleanup:
	./scripts/cleanup.sh