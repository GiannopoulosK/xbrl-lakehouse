.PHONY: help install lint format typecheck test check clean

help:
	@echo "install    create the venv and install pre-commit hooks"
	@echo "lint       ruff check and format check"
	@echo "format     apply ruff fixes and formatting"
	@echo "typecheck  mypy"
	@echo "test       pytest"
	@echo "check      lint, typecheck and test"
	@echo "clean      remove caches and build output"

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

clean:
	rm -rf .pytest_cache .mypy_cache .ruff_cache build dist
	find . -type d -name __pycache__ -prune -exec rm -rf {} +
