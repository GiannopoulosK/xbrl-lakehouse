# Load DATABRICKS_HOST and DATABRICKS_TOKEN from .env when it exists.
-include .env
export DATABRICKS_HOST DATABRICKS_TOKEN

TARGET ?= dev

.PHONY: help install lint format typecheck test check validate deploy clean run ingest shell bootstrap

help:
	@echo "install    create the venv and install pre-commit hooks"
	@echo "lint       ruff check and format check"
	@echo "format     apply ruff fixes and formatting"
	@echo "typecheck  mypy"
	@echo "test       pytest"
	@echo "check      lint, typecheck and test"
	@echo "validate   validate the bundle (TARGET=dev|demo, default dev)"
	@echo "deploy     deploy the bundle (TARGET=dev|demo, default dev)"
	@echo "clean      remove caches and build output"
	@echo "run        run a deployed job (JOB=name)"
	@echo "ingest     download EDGAR files to the volume (ARGS=\"--cik 320193\" etc.)"
	@echo "shell      IPython with sec, db, volume and universe preloaded"
	@echo "bootstrap  create the catalog and landing volume if missing (run once per workspace)"

install:
	uv sync
	uv run pre-commit install

lint:
	uv run ruff check .
	uv run ruff format --check .

format:
	uv run ruff check --fix .
	uv run ruff format .

typecheck:
	uv run mypy

test:
	uv run pytest

check: lint typecheck test

validate:
	databricks bundle validate --strict -t $(TARGET)

deploy:
	databricks bundle deploy -t $(TARGET)

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache build dist
	find . -type d -name __pycache__ -prune -exec rm -rf {} +

run:
	databricks bundle run -t $(TARGET) $(JOB)

ingest:
	uv run xbrl-ingest edgar $(ARGS)

shell:
	uv run ipython -i scripts/shell.py

bootstrap:
	uv run python scripts/bootstrap_workspace.py
