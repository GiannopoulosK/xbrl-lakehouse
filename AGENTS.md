# AGENTS.md

Notes for coding agents working in this repo.

## Project

A financial-reporting lakehouse on Databricks (Free Edition). It ingests XBRL filings from
SEC EDGAR and ESEF, maps them to a small set of comparable metrics, and keeps every
reported version of every value. Bronze, Silver and Gold layers live in Unity Catalog.
dbt builds Gold, and Databricks Asset Bundles deploy the jobs.

Local notes that are never committed live in `local/` (git-ignored): the project
specification (`local/xbrl_lakehouse project specification.md`. Decisions live in `docs/adr/`.

## Commands

```sh
make install     # uv sync + pre-commit hooks
make check       # lint, typecheck and test; run this before saying something works
make lint        # ruff check and format check (make typecheck: mypy; make test: pytest)
make format      # apply ruff fixes and formatting
make validate    # validate the bundle (TARGET=dev|demo, default dev)
make deploy      # deploy the bundle to TARGET
make run         # run a deployed job on TARGET (JOB=pipeline by default)
make ingest      # download EDGAR, ESEF and ECB files (config/universe.toml) to the volume
                 # (LIMIT=50: the next 50 US companies, new ones first)
make universe    # add the S&P 500 companies config/universe.toml lacks, and write the seed
make shell       # IPython with the clients and config preloaded (scripts/shell.py)
make bootstrap   # create the catalog and landing volume if missing (once per workspace)
make seeds       # write dbt/seeds/companies.csv from config/universe.toml (after changing it)
make dbt-parse   # check the dbt project (Gold) without a warehouse
make dbt-build   # build and test Gold on the warehouse, in TARGET's schemas (from the bundle)
make api         # serve the API over TARGET's Gold on localhost:8010 (PORT)
make web         # serve the web app on localhost:5180 (needs make api); make app runs both
make web-install # install the web app's packages (Node 22)
make web-types   # write web/openapi.json and the app's types, after changing the API
make web-check   # lint, types, tests and build of web/; run it after changing web/
make stack       # the deployed site in Docker on localhost:8020, with a fresh copy of Gold
make stack-down  # stop it
make sync        # copy TARGET's Gold to the Postgres in XBRL_SYNC_DATABASE_URL (ADR 22)
make test-postgres # the API's queries and the sync on Postgres; after changing either
make idempotency # snapshot Silver and Gold, run the job, check nothing changed (TARGET)
make blog        # serve the blog (blog/) on localhost:8030; make blog-build checks it
```

Run tools through uv (`uv run pytest tests/unit/test_x.py`). Don't use pip.

## Rules

- Python 3.12 only. Databricks serverless runs 3.12, so don't raise the version or use
  newer syntax.
- Pin every direct dependency exactly: `uv add --bounds exact <pkg>` (`--dev` for
  tooling). `exclude-newer` in pyproject.toml is a supply-chain cooldown. Leave it in.
- Business logic goes in `src/xbrl_lakehouse/`. Notebooks are only for the demo and the
  lineage walkthrough.
- Every transformation needs a local test on frozen fixtures (`tests/fixtures/`) before it
  runs on Databricks.
- Create a directory only when the phase that needs it starts. Don't scaffold ahead.
- Every design decision that had a real alternative gets a short ADR in `docs/adr/`.
- Code must pass mypy in strict mode. Add type hints rather than `# type: ignore`.
- Never commit secrets. The Databricks token and API keys go in `.env` (git-ignored) and
  GitHub secrets. `.env.example` lists the variable names.

## Code style

- Keyword arguments. Every function and method in `src/`, `scripts/` and `tests/` takes
  its parameters keyword-only (a `*` after `self`/`cls`), and every call names its
  arguments: `client.ensure_schema(catalog=c, schema=s)`, not `ensure_schema(c, s)`.
  mypy rejects a positional call, and `tests/unit/test_code_style.py` rejects a
  positional parameter. The exceptions are functions that something else calls
  with arguments in a fixed order:
  - Pydantic validators, dunder methods other than `__init__`, and pytest tests and
    fixtures are left alone.
  - A callback that a library calls positionally takes those parameters
    positional-only, with a `/` and a docstring saying why. Examples: an argparse
    `type`, foreachBatch's batch and batch ID, an httpx handler.
  - `*args` stays positional. Make the other parameters keyword-only.
  - For a table of functions called later, use a Protocol with a keyword-only
    `__call__` (as in `silver/protocols.py`), not `Callable`.
  - Library calls: name any argument whose meaning the value doesn't show (flags,
    numbers, a second string). Leave positional-only parameters, `*args` and the
    obvious single argument alone (`sf.col("x")`, `len(rows)`). Ruff's FBT rules
    reject a bare `True`/`False` passed by position.
- Use Pydantic models for data containers in Python (API payloads, settings, config,
  run results), not dataclasses.
- Tables are defined in SQL DDL files, not in Python: `<layer>/sql/<table>.sql` with
  `CREATE TABLE IF NOT EXISTS {table}`, a type and a `COMMENT` on every column. The file
  sits in the package whose code writes the table, whatever schema the table is in.
  `<layer>/tables.py` lists the tables (`common.tables.TableDefinition`, or a subclass
  with merge keys). A Spark test creates each table from its file and checks that the
  transform writes exactly its columns.
  The Postgres copies in `serving/sql/` (ADR 22) follow the dbt contract instead: plain
  `CREATE TABLE` with no schema, and a `COMMENT ON COLUMN` for each column.
- No module-level functions in `src/`. Put behaviour in classes (for example
  `EdgarIngestionService`, `SecService`); `@staticmethod` and `@classmethod` are fine.
  Tests stay as plain pytest functions.
- Models (Pydantic models and the enums they use) go in the package's `schemas.py`, even
  if there is only one. Spark `StructType`s (read schemas for JSON) go in the package's
  `spark_schemas.py`. Settings go in `settings.py`, errors in `errors.py`, and
  Protocols in `protocols.py` of the package that uses them (not the one that
  implements them).
- No docstring at the top of a module. Class and function docstrings are fine.
- External integrations live in `src/xbrl_lakehouse/integrations/<name>/`: `client.py`
  (auth and API calls), and as needed `service.py` (logic specific to that system),
  `schemas.py`, `settings.py`, `errors.py`. The rate-limited, retrying HTTP layer is
  shared: `integrations/http_adapter.py`. Workflows that span integrations live in
  the package that uses them (for example `ingest/`).

- The web app (`web/`) is TypeScript in strict mode, formatted by Prettier. Never edit
  `web/src/api/schema.ts`: it is generated. Pin npm packages exactly, and install them
  with `--before=<7 days ago>`.

## Git

- Don't commit or push. Leave changes for the maintainer to review, and suggest a commit
  message.
- No AI attribution in commits or PRs (no `Co-Authored-By` trailers, no "Generated with" lines).
- Keep commit messages short and in the imperative ("Add Company Facts parser").
