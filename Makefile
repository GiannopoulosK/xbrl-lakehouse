# Load DATABRICKS_HOST and DATABRICKS_TOKEN from .env when it exists.
-include .env
export DATABRICKS_HOST DATABRICKS_TOKEN

TARGET ?= dev

# dbt runs outside the project environment: dbt-databricks pins an older
# databricks-sdk than the project uses. Same versions as the job's dbt task.
DBT := uvx --python 3.12 --from dbt-core==1.12.7 --with dbt-databricks==1.13.1 dbt
# Schema prefix of the target: dev_<user>_ for dev (development mode), empty for demo.
SCHEMA_PREFIX ?=
DBT_FLAGS = --project-dir dbt --profiles-dir dbt/profiles \
	--vars '{silver_schema: $(SCHEMA_PREFIX)silver, ops_schema: $(SCHEMA_PREFIX)ops}'

.PHONY: help install lint format typecheck test check validate deploy clean run ingest shell bootstrap dbt-parse dbt-build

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
	@echo "dbt-parse  check the dbt project without a warehouse"
	@echo "dbt-build  build and test Gold on the warehouse (SCHEMA_PREFIX=dev_<user>_, DBT_HTTP_PATH)"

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
	rm -rf .pytest_cache .mypy_cache .ruff_cache build dist dbt/target dbt/logs
	find . -type d -name __pycache__ -prune -exec rm -rf {} +

run:
	databricks bundle run -t $(TARGET) $(JOB)

ingest:
	uv run xbrl-ingest edgar $(ARGS)

shell:
	uv run ipython -i scripts/shell.py

bootstrap:
	uv run python scripts/bootstrap_workspace.py

dbt-parse:
	$(DBT) parse $(DBT_FLAGS)

dbt-build:
	DBT_SCHEMA=$(SCHEMA_PREFIX)gold $(DBT) build $(DBT_FLAGS)
