COMPOSE := docker compose
# Run as the host user so files written to the bind mount (caches) are owned by them,
# e.g. in CI where the checkout is not owned by the image's uid 1000.
RUN := $(COMPOSE) run --rm --no-deps --user $(shell id -u):$(shell id -g) bot

.DEFAULT_GOAL := help
.PHONY: help build up up-prod down restart logs shell lint format test

help: ## Show available targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-10s\033[0m %s\n", $$1, $$2}'

.env:
	cp .env.example .env
	@echo "Created .env - set BOT_TOKEN before starting the bot."

build: ## Build the dev image
	$(COMPOSE) build

up: .env ## Start the bot in dev mode (auto-reload)
	$(COMPOSE) up -d --build

up-prod: .env ## Start the bot without the dev override
	$(COMPOSE) -f docker-compose.yml up -d --build

down: ## Stop and remove containers
	$(COMPOSE) down

restart: ## Restart the bot container
	$(COMPOSE) restart bot

logs: ## Follow bot logs
	$(COMPOSE) logs -f bot

shell: ## Open a shell in a fresh bot container
	$(RUN) bash

lint: ## Check lint and formatting
	$(RUN) sh -c "ruff check . && ruff format --check ."

format: ## Auto-fix lint issues and format code
	$(RUN) sh -c "ruff format . && ruff check --fix ."

test: ## Run tests; select with T=tests/test_x.py::test_y
	$(RUN) pytest $(T)
