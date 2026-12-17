# xbrl-lakehouse

A financial-reporting lakehouse on Databricks. It ingests XBRL filings from SEC EDGAR (US)
and ESEF (EU), maps them to a small set of comparable metrics, and keeps every reported
version of every value.

Work in progress.

## Setup

Requires [uv](https://docs.astral.sh/uv/).

```sh
make install   # creates .venv with Python 3.12 and installs the pre-commit hooks
make check     # lint, type check and tests
```

Run `make help` for the other targets.

## Ingestion

The downloader, `xbrl-ingest`, runs on your machine, not on Databricks (ADR 2). It
fetches each company's EDGAR submissions, their history files and Company Facts, and
writes them to the landing volume with a manifest per run (ADR 3).

1. Copy `.env.example` to `.env` and fill in:
   - `DATABRICKS_HOST` and `DATABRICKS_TOKEN`, for the volume.
   - `SEC_USER_AGENT`: your name or project and a contact email, for example
     `xbrl-lakehouse jane@example.com`. The SEC refuses requests without one (HTTP 403).
   - `XBRL_LANDING_ROOT` (optional): the landing volume, if not
     `/Volumes/xbrl_lakehouse/landing/raw_files`.
2. Once per workspace, create the catalog and landing volume: `make bootstrap`.
3. Download: `make ingest` for every company in `config/universe.toml`, EDGAR
   (SEC) then ESEF (filings.xbrl.org), then the ECB's euro reference rates, one file
   per year (ADR 15). `make ingest SOURCES=edgar ARGS="--cik 320193"`
   downloads one US company, `make ingest SOURCES=esef ARGS="--lei 2138001CNF45JP5XZK38"`
   one EU company. `make ingest SOURCES=edgar LIMIT=50` downloads the next 50 US
   companies: new ones first, then those downloaded longest ago. All 499 are about
   2.5 GB (ADR 23). `ARGS="--local-dir out/"` writes to a local folder instead of the
   volume.

`make universe` adds the S&P 500 companies that `config/universe.toml` lacks, and says
which it left out and why.

Files land at `{landing_root}/{edgar,esef,ecb}/{date}/{run_id}/` and only when their content
changed since the last upload; the manifest at `{landing_root}/manifests/{date}/{run_id}.jsonl`
lists every file the run tried, as `uploaded`, `unchanged`, `skipped` (an ESEF report's
other language copies, ADR 13) or `failed`. The exit status
is 0 when every file succeeded, 1 when some downloads failed, 2 for bad arguments, and 3
when the run stopped early (a 403 or a storage error). Run commands from the repository
root, where `config/universe.toml` is.

`make shell` opens IPython with an SEC client, a Databricks client and the landing
volume ready (`scripts/shell.py`), for trying calls by hand.

## Pipeline

`make deploy TARGET=dev` deploys the job; `make run TARGET=dev` runs it. Its tasks:
`bronze` loads new landed files; `silver_submissions`, `silver_facts`, then
`silver_fsds` and `silver_esef` merge them into Silver; `silver_ecb` loads the
exchange rates beside them; `silver_metrics` rebuilds the metric values; `gold`
runs `dbt build` (models, unit tests and data tests) on the SQL warehouse. Quality
results go to `ops.dq_results`, rejected facts to `silver.facts_quarantine`.

Gold alone: `make dbt-build TARGET=dev` builds and tests it from the current
Silver, in the target's schemas and on its warehouse, as the bundle resolves them.
`make dbt-parse` checks the dbt project without a warehouse.

`make idempotency TARGET=dev` checks that a second run on the same input changes
nothing: it snapshots the row count and checksum of every Silver and Gold table,
runs the job, snapshots again and compares (exit status 1 if a table differs).

Gold's columns are a contract (ADR 19): a build fails if a model's columns or types
differ from `dbt/models/gold/schema.yml`. Company names, tickers and countries come
from `dbt/seeds/companies.csv`, which `make seeds` writes from
`config/universe.toml`.

### Rebuilding from Bronze

Silver and Gold can be rebuilt from Bronze at any time:

1. Drop the target's Silver and Gold tables and views (`DROP TABLE` / `DROP VIEW`
   in `dev_<user>_silver` and `dev_<user>_gold`).
2. Delete the Silver stream checkpoints: the `silver/` folder of the checkpoints
   volume, `/Volumes/xbrl_lakehouse/dev_<user>_ops/checkpoints/silver`.
3. `make run TARGET=dev`.

With the 10-company slice this takes about 6 minutes end to end (2026-12-16:
138,703 facts, 2,260 metric values, 264,498 exchange rates). Gold comes out the
same as the incremental build; `silver.filings` may point at another copy of an
unchanged submissions file (ADR 6), and `silver.metric_mapping` keeps only the
current mapping version. Bumping `SilverConfig.PIPELINE_VERSION` (and the dbt
`pipeline_version` var) rebuilds Silver beside the old rows instead.

## API

`make api TARGET=dev` serves a read-only API over Gold at http://localhost:8010, with
interactive docs at `/docs`. It needs `DATABRICKS_HOST` and `DATABRICKS_TOKEN` in `.env`,
and reads the schema and warehouse from the bundle. It has no authentication: keep it
on your machine.

| Endpoint | Returns |
|---|---|
| `GET /companies` | The companies; filter by `country`, `reporting_standard` |
| `GET /companies/{id}/financials` | Metrics by fiscal year; `metric`, `from`, `to`, `as_of`, `currency` |
| `GET /companies/{id}/history` | Every reported version of each value; `metric`, `from`, `to` |
| `GET /compare` | The latest values of 2 to 10 companies, in EUR by default; `company`, `metric`, `from`, `to`, `currency` |
| `GET /facts/{id}/lineage` | A value back to its mapping, fact, filing and downloaded file |
| `GET /coverage` | How each year's own report gave each metric, or why not; `metric`, `from`, `to` |
| `GET /metrics` | The metrics and their definitions |
| `GET /health` | Whether the warehouse answers. It wakes a stopped warehouse |

The ID of a company is its CIK (10 digits) or LEI. For example, GoPro's 2025 net income as
known before its 10-K/A:

```sh
curl "localhost:8010/companies/0001500435/financials?metric=net_income&from=2025&as_of=2026-06-30"
```

Answers are cached for 5 minutes. The first one after a pause waits for the warehouse
to start (ADR 20).

## Web app

A React app over the API (ADR 21): figures by company, comparisons, revisions, coverage,
and each figure's path back to its filing. It needs Node 22.

```sh
make web-install   # once
make app           # the API and the web app; then open http://localhost:5180
```

After changing the API, run `make web-types`. `make web-check` runs the app's checks.

## Deployment

The public site does not query Databricks. `make sync` copies the Gold tables it needs
into Postgres, and one Docker image serves the web app and the API from there (ADR 22).

To run exactly that on this machine, with Docker, set the `POSTGRES_*` variables in `.env`
(see `.env.example`), then:

```sh
make stack        # Postgres, a fresh copy of dev's Gold, the site on http://localhost:8020
make stack-down   # stop it
```

`compose.yaml` is the deployment: only the site can reach the database.
`compose.override.yaml`, which Docker Compose adds by itself, opens the database to this
machine for `make sync` and the tests. `docker compose -f compose.yaml up --detach` leaves
it out.

To host it for free:

1. Create a Postgres database on [Neon](https://neon.com), in Frankfurt. Put its
   connection string in `.env` as `XBRL_SYNC_DATABASE_URL`, and run `make sync`.
2. On [Render](https://render.com), choose New > Blueprint and pick this repository.
   `render.yaml` describes the service. Give it the same connection string when it asks
   for `XBRL_API_DATABASE_URL`.

Run `make sync` again after each pipeline run. It replaces the whole `gold` schema of that
database while the site keeps running, so keep nothing else there.
