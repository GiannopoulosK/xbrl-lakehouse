# ADR 1: Platform and spike results

**Status:** Accepted
**Date:** 2026-12-14

## Context

The project needs a lakehouse platform with object storage, a table format with
`MERGE`, a scheduler, a SQL engine for dbt and lineage, at no cost. Databricks Free
Edition offers all of these, with documented limits: serverless compute only, outbound
internet restricted to trusted domains, one 2X-Small SQL warehouse, at most 5
concurrent job tasks, one active Lakeflow pipeline per type, no SLA, and inactive
accounts may be deleted.

Phase 0 ran ten checks on the workspace to find out which parts of the design hold up
under those limits.

## Decision

Build on Databricks Free Edition:

- Unity Catalog: catalog `xbrl_lakehouse` with schemas `landing`, `bronze`, `silver`,
  `gold` and `ops`. Raw files live in the volume `landing.raw_files`.
- Compute: serverless jobs on environment version 5. Python is pinned to 3.12 to match
  it (3.12.3), and because `databricks-connect` requires 3.12.
- Bronze: Auto Loader with `trigger(availableNow=True)`.
- Silver: PySpark with `MERGE` on the fact key.
- Gold: dbt Core with dbt-databricks on the SQL warehouse, run as a `dbt_task` in jobs
  and from CI.
- Orchestration with Databricks Jobs. Deployment with a Databricks bundle that has a
  `dev` and a `demo` target. The targets are schema namespaces in one workspace, not
  isolated environments.

## Spike results

All checks ran on 2026-12-14 and passed.

| # | Check | Result |
|---|---|---|
| 1 | Outbound HTTP from a job | EDGAR and filings.xbrl.org both returned 200 |
| 2 | Upload to a volume from outside | Laptop and GitHub Actions; all SHA-256 hashes matched, also when computed in SQL. About 24 MB/s from Actions |
| 3 | Auto Loader with AvailableNow | 3 rows, then 0 on re-run, then 1 for a new file. A changed file was ignored |
| 4 | PySpark parse and `MERGE` (blocking) | Apple Company Facts, 25,604 facts. Second run: same row count and checksum, 0 inserted |
| 5 | dbt build | Passed from a laptop, GitHub Actions and a `dbt_task` |
| 6 | Jobs | Two tasks with a dependency, a 5-minute schedule and a retry; scheduled runs retried as expected |
| 7 | Bundle deploy from CI | Validate, deploy, run and destroy from GitHub Actions |
| 8 | External services | A job reached openrouter.ai and huggingface.co and called a workspace-served Llama 3.3 endpoint. A local FastAPI app queried the warehouse |
| 9 | Lineage | The lineage API showed both edges of a two-step table chain |
| 10 | Liquid clustering | `CLUSTER BY` and `OPTIMIZE` succeeded |

## Consequences

- No fallback from the spec is needed. The architecture stays as specified.
- Findings that later work depends on:
  - Auto Loader skips files that change after they were loaded, so files in the landing
    volume must never be overwritten (see ADR 2).
  - Development mode pauses job schedules. A schedule only runs in `dev` if the job sets
    `pause_status: UNPAUSED` explicitly.
  - Serverless runs Spark in ANSI mode: integer overflow raises an error instead of
    wrapping.
- Limits we accept:
  - `dev` and `demo` share one workspace, identity and compute.
  - One pipeline per type rules out Lakeflow pipelines for more than one job, which
    matters for the quality framework (ADR 8).
  - The workspace can be deleted after inactivity. The catalog, schemas and volume were
    created by hand and should move into code so the workspace can be rebuilt.
  - The access token expires and must be rotated in `.env` and GitHub secrets.
- Not yet proven:
  - An authenticated call to OpenRouter (no key yet). Do it at the start of Phase 4.
  - Whether liquid clustering speeds up queries at real data size. Measure in Phase 3.
