.PHONY: help install dev test lint format clean docker-up docker-down init-db seed

help:
	@echo "Permission Service - Development Commands"
	@echo ""
	@echo "Setup:"
	@echo "  make install       Install dependencies"
	@echo "  make init-db       Initialize database with schema"
	@echo "  make seed          Seed database with sample data"
	@echo ""
	@echo "Development:"
	@echo "  make dev           Run development server (requires docker-compose)"
	@echo "  make test          Run tests"
	@echo "  make lint          Run linting checks"
	@echo "  make format        Format code"
	@echo ""
	@echo "Docker:"
	@echo "  make docker-up     Start docker-compose services"
	@echo "  make docker-down   Stop docker-compose services"
	@echo ""
	@echo "Cleanup:"
	@echo "  make clean         Remove cache, logs, and build artifacts"

install:
	pip install -r requirements.txt

dev:
	docker-compose up -d
	sleep 5
	python scripts/init_db.py
	python run.py

docker-up:
	docker-compose up -d
	@echo "✓ Services started"
	@echo "  PostgreSQL: localhost:5432"
	@echo "  Redis:      localhost:6379"
	@echo "  API:        localhost:8000"

docker-down:
	docker-compose down

init-db:
	python scripts/init_db.py

seed:
	python scripts/seed_data.py

test:
	pytest tests/ -v --tb=short

lint:
	flake8 app/ tests/ --max-line-length=100
	mypy app/ --ignore-missing-imports

format:
	black app/ tests/ scripts/
	isort app/ tests/ scripts/

clean:
	find . -type d -name __pycache__ -exec rm -rf {} +
	find . -type f -name "*.pyc" -delete
	find . -type d -name ".pytest_cache" -exec rm -rf {} +
	find . -type d -name ".mypy_cache" -exec rm -rf {} +
	find . -type d -name ".coverage*" -exec rm -rf {} +
	find . -type d -name "htmlcov" -exec rm -rf {} +

.DEFAULT_GOAL := help
