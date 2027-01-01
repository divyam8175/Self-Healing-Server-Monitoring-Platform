.PHONY: install lint format test up down logs e2e measure clean

PYTHON ?= python3
COMPOSE ?= docker compose

install:
	cd backend && $(PYTHON) -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
	cd frontend && npm ci

lint:
	cd backend && .venv/bin/ruff check . && .venv/bin/ruff format --check .
	cd frontend && npm run lint && npm run format:check

format:
	cd backend && .venv/bin/ruff format . && .venv/bin/ruff check --fix .
	cd frontend && npm run format

test:
	cd backend && .venv/bin/pytest -q --cov=app
	cd frontend && npm test

up:
	$(COMPOSE) up -d --build

down:
	$(COMPOSE) down -v

logs:
	$(COMPOSE) logs -f

e2e:
	$(PYTHON) scripts/e2e_recovery.py --scenario recover
	$(PYTHON) scripts/e2e_recovery.py --scenario fail

measure:
	$(PYTHON) scripts/measure_recovery.py --runs 5

clean:
	$(COMPOSE) down -v --remove-orphans
	rm -rf backend/.pytest_cache backend/.ruff_cache backend/.coverage backend/selfheal.db
	rm -rf frontend/dist frontend/coverage
