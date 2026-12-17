# ADR 22: The public site reads a copy of Gold in Postgres

**Status:** Accepted
**Date:** 2026-12-17

## Context

The site should be public and cost nothing. Free Edition has a daily compute quota,
and using it up stops the pipeline too. The warehouse takes several seconds to start.
The tables the API reads hold about 12,000 filed versions, 1 MB in Delta, and change
only when the pipeline runs.

## Options

| | API on the warehouse | Copy in Postgres | Static JSON files |
|---|---|---|---|
| A visitor uses the Databricks quota | Yes | No | No |
| Databricks token on the public host | Yes | No | No |
| Works as an API | Yes | Yes | No |
| Extra work | None | A sync, and SQL that runs on both | An export, and filters rewritten in the browser |

For Postgres: Render's free database is deleted after 30 days. Neon's free plan has no
end date, with 1 GB and 100 compute hours a month, and stops after 5 idle minutes.

Redis was considered for caching. One process has nothing to share a cache with, and
Postgres answers in milliseconds.

## Decision

- `make sync` copies the columns the API reads from a target's Gold into the schema
  `gold` of a Postgres database. It builds the new copy beside the old one and swaps
  their names, in one transaction. An empty Gold table, or rows that do not belong
  together, leave the old copy in place. Replacing the tables themselves deadlocked
  with queries that were reading them.
- The sync runs where the downloader runs, not as a job task: Free Edition jobs reach
  trusted domains only (ADR 2). Run it after the pipeline, not during.
- The API reads the warehouse or Postgres, depending on which of
  `XBRL_API_WAREHOUSE_ID` and `XBRL_API_DATABASE_URL` is set. The SQL is the same;
  `financials_as_of` exists in both, as a dbt macro and in `serving/sql/`.
- One Docker image serves the web app at `/` and the API at `/api`. It has no
  Databricks connector and no token.
- Hosting: Render's free plan for the image (`render.yaml`), Neon's for Postgres.
  `make stack` runs the same image and Postgres on this machine.

## Consequences

- The copy before the current one stays in `gold_previous` until the next sync.
- The site is as fresh as the last sync, plus up to 5 minutes of cache.
- Render stops a free service after 15 idle minutes. The next visitor waits about a
  minute.
- The query tests run on Spark and on Postgres. The Postgres half is skipped when
  `XBRL_TEST_DATABASE_URL` is not set; CI sets it, and `make test-postgres` does.
- On 2026-12-17 every company's values, versions and coverage were the same from both
  sources, with a median answer of 16 ms from a local Postgres and 1.9 s from the
  warehouse, six requests at a time.
- Render's health check asks for the page, not for `/api/health`, which would keep
  Neon running and use up its hours.
- There is no login and no rate limit. The data is public and the site cannot write:
  its queries run in read-only transactions.
