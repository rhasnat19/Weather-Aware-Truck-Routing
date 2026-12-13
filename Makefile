.DEFAULT_GOAL := help
BACKEND := uv --directory backend run
FRONTEND := npm --prefix frontend run

.PHONY: help setup dev dev-backend dev-frontend test test-backend test-frontend \
	lint fmt typecheck build check api-types api-fixtures secrets-scan

help: ## List targets
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-14s %s\n", $$1, $$2}'

setup: ## Install dependencies, create local .env, migrate the local DB
	uv --directory backend sync
	npm --prefix frontend ci
	@test -f backend/.env || cp backend/.env.example backend/.env
	$(BACKEND) python manage.py migrate --noinput

dev: ## Run Django (:8000) and Vite (:5173) together
	$(MAKE) -j2 dev-backend dev-frontend

dev-backend: ## Run the Django dev server
	$(BACKEND) python manage.py runserver 127.0.0.1:8000

dev-frontend: ## Run the Vite dev server
	$(FRONTEND) dev

test: test-backend test-frontend ## Run all tests

test-backend: ## Run pytest
	$(BACKEND) pytest

test-frontend: ## Run vitest
	$(FRONTEND) test

lint: ## Lint and format-check both apps
	$(BACKEND) ruff check .
	$(BACKEND) ruff format --check .
	$(FRONTEND) lint
	$(FRONTEND) format:check

fmt: ## Auto-format both apps
	$(BACKEND) ruff format .
	$(BACKEND) ruff check --fix .
	$(FRONTEND) format

typecheck: ## mypy (strict) and tsc
	$(BACKEND) mypy .
	$(FRONTEND) typecheck

build: ## Production build of the frontend
	$(FRONTEND) build

check: lint typecheck test build secrets-scan ## Every gate CI runs except the API-contract check

api-types: ## Regenerate OpenAPI schema and frontend TS types from Django
	$(BACKEND) python manage.py spectacular --validate --fail-on-warn --file ../frontend/src/api/openapi.yaml
	$(FRONTEND) gen:api

api-fixtures: ## Rewrite the frontend's sample-plan fixtures from the backend serializers
	$(BACKEND) pytest apps/routing/tests/test_frontend_fixtures.py --update-fixtures

secrets-scan: ## Fail if a key-shaped string sits in tracked or untracked files
	@sh scripts/secrets-scan.sh
