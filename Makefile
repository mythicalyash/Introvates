SHELL := /bin/bash
.PHONY: install run test cold-start determinism audit build docker

install:
	cd backend && uv sync --dev
	cd frontend && npm ci

run:
	./run.sh

test:
	cd backend && uv run pytest --cov --cov-report=term-missing
	cd frontend && npm run test && npm run build

cold-start:
	rm -rf backend/artifacts/ml backend/.pytest_cache
	cd backend && uv run python scripts/verify_determinism.py

determinism:
	cd backend && uv run python scripts/verify_determinism.py --no-wipe

audit:
	cd backend && uv run pytest tests/test_production_hardening.py -k "zero_hardcoded" -v
	cd frontend && npx vitest run tests/no-hardcoded-data.test.ts

build:
	cd frontend && npm run build

docker:
	docker compose up --build
