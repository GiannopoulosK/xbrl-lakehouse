# ADR 18: An API and a web app over Gold

**Status:** Accepted
**Date:** 2026-12-17

## Context

The spec limits the MVP to OpenAPI docs and a notebook or SQL dashboard, and lists any
other frontend as a non-goal. The pipeline now runs the full universe of 50 companies.
What Gold is good at (revisions, as-of values, explained nulls, lineage) is hard to
show in a dashboard.

## Options

| | Dashboard only (the spec) | FastAPI and React over Gold | Streamlit |
|---|---|---|---|
| Shows coverage and comparisons | Yes | Yes | Yes |
| Drill-down from a value to its filing | Poor | Yes | Possible |
| API others can call | No | Yes | No |
| Work | Small | Largest | Medium |

## Decision

- A FastAPI backend, `src/xbrl_lakehouse/api/`, and a React frontend, `web/`. The
  Databricks SQL dashboard stays planned beside them.
- The browser talks to the API only. The Databricks token stays in the API's
  environment.
- Both are built on the 50 companies, before the universe grows.
- Both run locally first. Hosting them on Databricks Apps depends on what Free Edition
  allows, which is not checked yet.

## Consequences

- The frontend non-goal of the spec no longer holds.
- Gold has a user outside dbt, so its columns need to be stable (ADR 19).
