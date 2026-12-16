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
   one EU company. `ARGS="--local-dir out/"` writes to a local folder instead of the
   volume.

Files land at `{landing_root}/{edgar,esef,ecb}/{date}/{run_id}/` and only when their content
changed since the last upload; the manifest at `{landing_root}/manifests/{date}/{run_id}.jsonl`
lists every file the run tried, as `uploaded`, `unchanged`, `skipped` (an ESEF report's
other language copies, ADR 13) or `failed`. The exit status
is 0 when every file succeeded, 1 when some downloads failed, 2 for bad arguments, and 3
when the run stopped early (a 403 or a storage error). Run commands from the repository
root, where `config/universe.toml` is.

`make shell` opens IPython with an SEC client, a Databricks client and the landing
volume ready (`scripts/shell.py`), for trying calls by hand.
