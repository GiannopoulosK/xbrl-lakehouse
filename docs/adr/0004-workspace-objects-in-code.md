# ADR 4: Workspace objects in code

**Status:** Accepted
**Date:** 2026-12-14

## Context

The catalog, the five schemas and the landing volume were created by hand during the
spike. ADR 1 noted that they should move into code: Free Edition may delete an inactive
workspace, and the project must be rebuildable from Git.

Two copies of the pipeline run in one workspace. `dev` uses development mode and
`demo` uses production mode (ADR 1). Development mode prefixes every schema the bundle
owns with `dev_<user>_`. The `schema_prefix` variable that the bundle used before would
have doubled that prefix to `dev_<user>_dev_bronze`.

Some objects hold data that must outlive a deploy. The landing volume holds every
download, and the downloader writes to it from outside Databricks (ADR 2). Both targets
read the same downloads.

## Options

| | Everything in the bundle | Bundle for per-target objects, a script for shared ones |
|---|---|---|
| Landing volume | One per target, or one target owns the shared one | Created once, outside any target |
| `bundle destroy -t dev` | Can delete the landing volume and its downloads | Leaves shared objects alone |
| Catalog | Bundle `catalogs` resource, owned by one target | Script |
| Rebuild steps | Deploy | `make bootstrap`, then deploy |

For the four hand-made schemas, binding them to the bundle was also an option. They were
empty, so they were dropped instead and the first deploy of each target creates them.
This also tests creating them from code, which binding never would.

## Decision

- **Bundle** (`resources/schemas.yml`): schemas `bronze`, `silver`, `gold`, `ops` and
  volume `ops.checkpoints`, per target. Development mode names them
  `dev_<user>_bronze` and so on. The `schema_prefix` variable is gone. Jobs get schema
  names from `${resources.schemas.<name>.name}`.
- **Script** (`scripts/bootstrap_workspace.py`, `make bootstrap`): the catalog
  `xbrl_lakehouse`, the schema `landing` and the volume `landing.raw_files`. The
  script creates what is missing and never deletes anything. The landing path comes from
  `XBRL_LANDING_ROOT`, the same setting the downloader uses. The jobs read it from the
  bundle variable `landing_root`, whose default, `/Volumes/${var.catalog}/landing/raw_files`,
  is the same path; a different landing volume needs `BUNDLE_VAR_landing_root` set to
  match (`tests/unit/test_bundle.py` checks the defaults agree).
- The demo schemas have `lifecycle.prevent_destroy`, so a `bundle destroy -t demo`
  fails instead of dropping the demo tables. Dev schemas can be destroyed and rebuilt
  freely.

Rebuilding a workspace from scratch is `make bootstrap`, `make ingest`, then
`make deploy TARGET=<target>` and a run of the pipeline job.

## Consequences

- Dev and demo never share a table. Both read the same landing volume, which only the
  downloader writes to.
- A new shared object, such as an ESEF landing folder, goes in the bootstrap script, not
  the bundle.
- The bootstrap needs `CREATE CATALOG` rights the first time. On Free Edition the owner
  has them.
