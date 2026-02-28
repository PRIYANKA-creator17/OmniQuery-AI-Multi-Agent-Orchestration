.PHONY: bootstrap serve serve-ui test lint eval docker-up docker-down clean help

PYTHON ?= python
MODEL  ?= phi

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-15s\033[0m %s\n", $$1, $$2}'

# ---------------------------------------------------------------------------
# Setup
# ---------------------------------------------------------------------------

bootstrap: ## Install deps, pull model, generate data, build index
	$(PYTHON) -m pip install -e ".[data,eval,dev]"
	@echo ""
	@echo "=== Pulling Ollama model: $(MODEL) ==="
	ollama pull $(MODEL)
	@echo ""
	@echo "=== Generating data ==="
	$(PYTHON) -m scripts.bootstrap
	@echo ""
	@echo "=== Bootstrap complete ==="
	@echo "Run 'make serve' to start the API server."

# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------

serve: ## Start FastAPI server at :8000
	$(PYTHON) -m api.main

serve-ui: ## Start Gradio UI at :7860
	$(PYTHON) app.py

# ---------------------------------------------------------------------------
# Quality
# ---------------------------------------------------------------------------

test: ## Run unit tests with coverage
	$(PYTHON) -m pytest tests/ -v --tb=short -q

lint: ## Run ruff linter and formatter check
	$(PYTHON) -m ruff check src/ api/ tests/ eval/
	$(PYTHON) -m ruff format --check src/ api/ tests/ eval/

lint-fix: ## Auto-fix lint issues
	$(PYTHON) -m ruff check --fix src/ api/ tests/ eval/
	$(PYTHON) -m ruff format src/ api/ tests/ eval/

eval: ## Run evaluation pipeline (CPU-friendly defaults)
	$(PYTHON) -m eval.runner

eval-full: ## Run full evaluation (all examples, slow)
	$(PYTHON) -m eval.runner --full

# ---------------------------------------------------------------------------
# Docker
# ---------------------------------------------------------------------------

docker-up: ## Start all services via docker compose
	docker compose up --build -d

docker-down: ## Stop all services
	docker compose down

docker-logs: ## Tail logs from all services
	docker compose logs -f

# ---------------------------------------------------------------------------
# Maintenance
# ---------------------------------------------------------------------------

clean: ## Remove generated artifacts (keeps source data)
	find . -type d -name __pycache__ -exec rm -rf {} + 2>/dev/null || true
	find . -type d -name .pytest_cache -exec rm -rf {} + 2>/dev/null || true
	rm -rf eval/reports/*.json
	rm -rf .ruff_cache
