# Load DATABRICKS_HOST and DATABRICKS_TOKEN from .env when it exists.
-include .env
export DATABRICKS_HOST DATABRICKS_TOKEN

TARGET ?= dev

JOB ?= pipeline

# The sources make ingest downloads, in order.
SOURCES ?= edgar esef ecb

# dbt runs outside the project environment: dbt-databricks pins an older
# databricks-sdk than the project uses. Same versions as the job's dbt task
# (tests/unit/test_dbt_project.py checks it).
DBT := uvx --python 3.12 --from dbt-core==1.12.7 --with dbt-databricks==1.13.1 dbt
DBT_PROJECT := --project-dir dbt --profiles-dir dbt/profiles

# The target's Silver, ops and Gold schema names, its SQL warehouse ID and its
# catalog, as the bundle resolves them: dev_<user>_silver in dev, silver in demo.
# Evaluated only by the recipes that use it.
BUNDLE_VALUES = $(shell databricks bundle validate -t $(TARGET) -o json 2>/dev/null \
	| uv run --quiet python -c "import json, sys; d = json.load(sys.stdin); \
	s = d['resources']['schemas']; \
	print(s['silver']['name'], s['ops']['name'], s['gold']['name'], \
	d['variables']['warehouse_id']['value'], d['variables']['catalog']['value'])" 2>/dev/null)

.PHONY: help install lint format typecheck test check validate deploy clean run ingest shell bootstrap dbt-parse dbt-build idempotency api seeds web web-install web-types web-check app sync stack stack-down test-postgres universe blog blog-build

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
	@echo "run        run a deployed job (JOB=name, default pipeline; TARGET=dev|demo)"
	@echo "ingest     download EDGAR, ESEF and ECB files to the volume (LIMIT=50 US companies, SOURCES=esef, ARGS=\"--lei ...\" etc.)"
	@echo "shell      IPython with sec, db, volume and universe preloaded"
	@echo "bootstrap  create the catalog and landing volume if missing (run once per workspace)"
	@echo "universe   add the S&P 500 companies config/universe.toml lacks, and write the seed"
	@echo "seeds      write dbt/seeds/companies.csv from config/universe.toml"
	@echo "dbt-parse  check the dbt project without a warehouse"
	@echo "dbt-build  build and test Gold on the warehouse, in the target's schemas (TARGET=dev|demo)"
	@echo "api        serve the API over the target's Gold on localhost (PORT=8010; TARGET=dev|demo)"
	@echo "web        serve the web app on localhost:5180, over a running make api"
	@echo "app        make api and make web together"
	@echo "web-install  install the web app's packages (Node 22)"
	@echo "web-types  write the web app's types from the API, after changing the API"
	@echo "web-check  lint, types, tests and build of the web app"
	@echo "sync       copy the target's Gold to the Postgres in XBRL_SYNC_DATABASE_URL (TARGET=dev|demo)"
	@echo "stack      the deployed site on this machine, in Docker, with a fresh copy of Gold (TARGET=dev|demo)"
	@echo "stack-down stop it (its database is kept)"
	@echo "test-postgres  the API's queries and the sync on the Postgres of make stack"
	@echo "idempotency  run the job again and check Silver and Gold did not change (TARGET=dev|demo)"
	@echo "blog       serve the blog on localhost:8030, reloading on changes"
	@echo "blog-build build the blog into build/blog, failing on any warning"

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

# Every source runs, even after one fails; the exit status is the last failure's.
# LIMIT is for EDGAR only: the next companies, new ones first (ADR 23).
ingest:
	@status=0; for source in $(SOURCES); do \
		limit=; if [ $$source = edgar ] && [ -n "$(LIMIT)" ]; then limit="--limit $(LIMIT)"; fi; \
		uv run xbrl-ingest $$source $$limit $(ARGS) || status=$$?; \
	done; exit $$status

shell:
	uv run ipython -i scripts/shell.py

bootstrap:
	uv run python scripts/bootstrap_workspace.py

# Adds to config/universe.toml. Review the change, and what it left out.
universe:
	uv run python -m xbrl_lakehouse.universe.cli
	$(MAKE) --no-print-directory seeds

# After changing config/universe.toml.
seeds:
	uv run python scripts/write_seeds.py

dbt-parse:
	$(DBT) parse $(DBT_PROJECT)

# Reads the schemas and warehouse from the bundle, so a dev build never touches
# demo. Stops if the bundle cannot be read (no credentials, invalid bundle).
dbt-build:
	$(eval VALUES := $(BUNDLE_VALUES))
	$(if $(word 4,$(VALUES)),,$(error Could not read the $(TARGET) schemas and warehouse from the bundle; see make validate TARGET=$(TARGET)))
	DBT_SCHEMA=$(word 3,$(VALUES)) DBT_HTTP_PATH=/sql/1.0/warehouses/$(word 4,$(VALUES)) \
		$(DBT) build $(DBT_PROJECT) \
		--vars '{silver_schema: $(word 1,$(VALUES)), ops_schema: $(word 2,$(VALUES))}'

# The API on this machine, over the target's Gold. Ctrl-C stops it.
PORT ?= 8010
api:
	$(eval VALUES := $(BUNDLE_VALUES))
	$(if $(word 5,$(VALUES)),,$(error Could not read the $(TARGET) schemas and warehouse from the bundle; see make validate TARGET=$(TARGET)))
	@echo "API docs: http://localhost:$(PORT)/docs (Ctrl-C stops it)"
	XBRL_API_CATALOG=$(word 5,$(VALUES)) XBRL_API_GOLD_SCHEMA=$(word 3,$(VALUES)) \
		XBRL_API_WAREHOUSE_ID=$(word 4,$(VALUES)) \
		uv run uvicorn xbrl_lakehouse.api.app:ApiApp.create --factory --port $(PORT)

web-install:
	npm --prefix web ci

web:
	API_URL=http://localhost:$(PORT) npm --prefix web run dev

# Both servers; Ctrl-C stops both.
app:
	@$(MAKE) --no-print-directory -j2 api web

web-types:
	uv run python -m xbrl_lakehouse.api.openapi
	npm --prefix web run types

web-check:
	npm --prefix web run lint
	npm --prefix web test
	npm --prefix web run build

# Run it after the pipeline, not during (ADR 22).
sync:
	$(eval VALUES := $(BUNDLE_VALUES))
	$(if $(word 5,$(VALUES)),,$(error Could not read the $(TARGET) schemas and warehouse from the bundle; see make validate TARGET=$(TARGET)))
	uv run python -m xbrl_lakehouse.serving.cli --catalog $(word 5,$(VALUES)) \
		--gold-schema $(word 3,$(VALUES)) --warehouse-id $(word 4,$(VALUES))

# The ports of the Compose files, which have the same defaults.
DB_PORT ?= 5434
SITE_PORT ?= 8020
export DB_PORT SITE_PORT
# Exported, not written into a command, so that make does not print the password.
LOCAL_DATABASE_URL = postgresql://$(POSTGRES_USER):$(POSTGRES_PASSWORD)@localhost:$(DB_PORT)/$(POSTGRES_DB)

stack: export XBRL_SYNC_DATABASE_URL = $(LOCAL_DATABASE_URL)
stack:
	docker compose up --detach --wait db
	$(MAKE) --no-print-directory sync
	docker compose up --detach --wait --build site
	@echo "The site: http://localhost:$(SITE_PORT)"

stack-down:
	docker compose down

test-postgres: export XBRL_TEST_DATABASE_URL = $(LOCAL_DATABASE_URL)
test-postgres:
	docker compose up --detach --wait db
	uv run pytest tests/spark/test_api_queries.py

# Validation criterion 3: snapshot Silver and Gold, run the job, snapshot again
# and compare. Meaningful only when nothing has landed since the last run.
IDEMPOTENCY_DIR := build/idempotency
idempotency:
	$(eval VALUES := $(BUNDLE_VALUES))
	$(if $(word 5,$(VALUES)),,$(error Could not read the $(TARGET) schemas and warehouse from the bundle; see make validate TARGET=$(TARGET)))
	$(eval SNAPSHOT := uv run python scripts/check_idempotency.py snapshot --catalog $(word 5,$(VALUES)) \
		--schema $(word 1,$(VALUES)) --schema $(word 3,$(VALUES)) --warehouse-id $(word 4,$(VALUES)))
	$(SNAPSHOT) --output $(IDEMPOTENCY_DIR)/before.json
	$(MAKE) run TARGET=$(TARGET)
	$(SNAPSHOT) --output $(IDEMPOTENCY_DIR)/after.json
	uv run python scripts/check_idempotency.py compare $(IDEMPOTENCY_DIR)/before.json $(IDEMPOTENCY_DIR)/after.json

# The blog (blog/), published by .github/workflows/pages.yml.
BLOG = uv run --only-group docs mkdocs
blog:
	$(BLOG) serve --config-file blog/mkdocs.yml --dev-addr localhost:8030

blog-build:
	$(BLOG) build --config-file blog/mkdocs.yml --strict
