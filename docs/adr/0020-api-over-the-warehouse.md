# ADR 20: How the API reads Gold

**Status:** Accepted
**Date:** 2026-12-17

## Context

The API (ADR 18) queries the one SQL warehouse Free Edition has. The warehouse stops
when idle, and takes several seconds to start. Measured from a laptop on 2026-12-17
with the warehouse running: opening a connection takes about 0.25 s, a query on Gold
0.25 to 0.45 s, closing 0.12 s.

## Options

| | SQL connector | Statement Execution API (`DatabricksClient`) | Copy Gold to Postgres or DuckDB |
|---|---|---|---|
| Typed values (decimal, date) | Yes | Text only | Yes |
| New dependency | Yes, with pandas | No | Yes, and a sync job |
| Answers without the warehouse | No | No | Yes |

## Decision

- `databricks-sql-connector`, in `integrations/databricks/sql_client.py`. Everything a
  caller sends is bound as a parameter.
- One connection per query. Connections are not thread-safe and expire when idle, and
  a pool would save about 0.4 s on queries the cache does not answer.
- Results are cached in memory for 5 minutes (`XBRL_API_CACHE_SECONDS`). Gold changes
  only when the pipeline runs.
- The connector gives up after 60 seconds, not its default of 15 minutes. A failed
  query is a 503 whose reason is only logged.
- The API reads Gold only. A value's ID is its `history_key`, and lineage comes from
  the provenance columns of `fct_financials_history`, with the reason for the mapping
  from `dim_mapping`.
- Values are JSON numbers. A double is exact to the cent below ten trillion.
- A value asked for in EUR with no ECB rate is null with the reason
  `no_exchange_rate`, which only the API uses.
- The API's packages are a uv dependency group, not dependencies of the wheel, which
  the Databricks jobs install.

## Consequences

- A request not in the cache takes 0.7 to 1.7 s, and longer while the warehouse
  starts. The frontend needs a loading state.
- After a pipeline run, the API may serve the previous values for up to 5 minutes.
- `/health` queries the warehouse each time, so polling it keeps the warehouse
  running.
- `tests/spark/test_api_queries.py` runs the API's SQL on local tables created from the
  contract, so a contract change that breaks the API fails in CI. The local Delta
  parser loses bound parameters, so that test writes them in as literals.
- There is no authentication. On the warehouse, the API is for local use. The public
  site reads a copy in Postgres (ADR 22).
