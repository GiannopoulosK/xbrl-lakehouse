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
