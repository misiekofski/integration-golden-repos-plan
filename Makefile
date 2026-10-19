# Task runner for the monorepo.
#
# Doc 01 §1 requires a Makefile with dev, test, lint, contract, up, down, deploy.
#
# **The audience is on Windows 11, where `make` is not installed.** Every target
# here has an exact equivalent in `make.ps1`, and the two are tested against each
# other by `scripts/check_task_parity.py` in CI. A quickstart that only works on a
# Mac burns the first 45 minutes of every lab, which doc 01 says in as many words.
#
#   make help      what you can run
#   make dev       the API, reloading, against the local stack
#   make check     everything CI checks, in CI's order

SHELL := /bin/bash
.DEFAULT_GOAL := help

REST := repos/golden-rest-python
UV := uv run --no-sync

.PHONY: help
help: ## Show this help
	@grep -hE '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

# --------------------------------------------------------------- environment

.PHONY: install
install: ## Create the virtualenv and install everything
	uv sync --all-packages --all-extras --all-groups

.PHONY: up
up: ## Start Postgres, Azurite, the JWT issuer and the OTel Collector
	docker compose -f $(REST)/compose.yaml up -d --wait

.PHONY: down
down: ## Stop the local stack, keeping volumes
	docker compose -f $(REST)/compose.yaml down

.PHONY: clean
clean: ## Stop the local stack and delete its data
	docker compose -f $(REST)/compose.yaml down -v
	rm -rf .mypy_cache .pytest_cache .ruff_cache $(REST)/load/summary.json

# ---------------------------------------------------------------------- run

.PHONY: dev
dev: ## Run the API with reload, against the local stack
	cd $(REST) && $(UV) uvicorn orders_api.main:create_app --factory --reload --port 8000

.PHONY: dev-nodb
dev-nodb: ## Run the API with no database and no auth -- Docker not required
	cd $(REST) && DATABASE_URL= AUTH_ENABLED=false LOG_JSON=false \
		$(UV) uvicorn orders_api.main:create_app --factory --reload --port 8000

.PHONY: token
token: ## Mint a local dev token (needs `up`)
	@curl -s -X POST localhost:8080/token -d 'scope=Orders.Read Orders.Write' \
		| python -c "import json,sys; print(json.load(sys.stdin)['access_token'])"

# -------------------------------------------------------------------- checks

.PHONY: lint
lint: ## ruff check + format check
	$(UV) ruff check .
	$(UV) ruff format --check .

.PHONY: format
format: ## Fix what ruff can fix
	$(UV) ruff check . --fix
	$(UV) ruff format .

.PHONY: types
types: ## mypy --strict
	$(UV) mypy packages/integration-platform/src $(REST)/src

.PHONY: test
test: ## Unit tests (fast; no Docker)
	$(UV) pytest -m "not integration and not contract"

.PHONY: test-integration
test-integration: ## Integration tests (needs Docker)
	$(UV) pytest -m integration

.PHONY: test-contract
test-contract: ## Schemathesis against the committed contract
	$(UV) pytest -m contract

.PHONY: contract
contract: ## Regenerate the contract and the schema, then check they are current
	cd $(REST) && $(UV) python scripts/export_openapi.py
	cd $(REST) && $(UV) python scripts/generate_schema.py
	cd $(REST) && $(UV) python scripts/check_deprecations.py

.PHONY: contract-check
contract-check: ## Fail if the committed contract or schema is stale (CI gate 4)
	cd $(REST) && $(UV) python scripts/export_openapi.py --check
	cd $(REST) && $(UV) python scripts/generate_schema.py --check
	cd $(REST) && $(UV) python scripts/check_deprecations.py

.PHONY: spectral
spectral: ## Lint the contract against the shared DBB ruleset (CI gate 5)
	npx --yes @stoplight/spectral-cli lint $(REST)/contracts/openapi.yaml \
		--ruleset spectral/dbb.yaml --fail-severity error

.PHONY: secrets
secrets: ## Scan for committed secrets (CI gate 2)
	gitleaks detect --redact --no-banner --config .gitleaks.toml

.PHONY: check
check: lint types test contract-check ## Everything CI checks, in CI's order
	@echo "All local gates passed. CI additionally runs: gitleaks, spectral,"
	@echo "oasdiff, integration, contract, Trivy and terraform validate."

# ----------------------------------------------------------------- load / infra

.PHONY: load
load: ## Run the k6 load test against a deployed environment
	k6 run $(REST)/load/orders.js -e BASE_URL=$${BASE_URL:?set BASE_URL} -e TOKEN=$${TOKEN:-}

.PHONY: plan
plan: ## terraform plan for the REST service
	cd $(REST)/infra && terraform init -backend=false && terraform validate && terraform plan

.PHONY: deploy
deploy: ## Deploy. CI does this on main via OIDC; locally it is for a personal env only.
	@echo "Deployment runs in CI via OIDC federation -- see .github/workflows/."
	@echo "For a personal environment: cd $(REST)/infra && terraform apply,"
	@echo "then: func azure functionapp publish \$$(terraform output -raw function_app_name)"
	@exit 1
