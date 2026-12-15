# ADR 11: Adding columns to existing tables

**Status:** Accepted
**Date:** 2026-12-15

## Context

Each table is defined by one DDL file, `CREATE TABLE IF NOT EXISTS` with a comment on
every column (AGENTS.md). The job runs that statement before writing, so a fresh
target gets the current columns, but a table that already exists keeps the columns it
was created with. The first change of that kind was the `error` column of
`ops.ingest_manifest` (ADR 3, failed downloads). The table exists on dev, and its
Auto Loader stream has a checkpoint, so dropping and recreating it would reload every
manifest.

## Options

| | Add missing DDL columns on create | Delta `mergeSchema` on write | A migration by hand per change |
|---|---|---|---|
| DDL file stays the one definition | Yes | No: the column appears without its comment, at the end | Yes, plus a script per change |
| Column position | As in the DDL | Always last | As written |
| Works for every writer | Yes: all tables go through `TableDefinition.create` | Only writers that set the option | Yes |
| Handles type changes, renames, drops | No | No | Yes |
| Easy to forget on one target | No | No | Yes |

## Decision

`TableDefinition.create` runs the DDL, then compares the existing table with the DDL's
columns and runs `ALTER TABLE ... ADD COLUMN` for each one missing, with its type and
comment, `AFTER` the column that precedes it in the DDL. A second run finds nothing
to add.

- Only additions are automatic. A column added this way must be nullable, because
  existing rows have no value for it; a `NOT NULL` column that is missing raises an
  error instead.
- Type changes, renames and drops are not handled. In Silver and Gold they go with a
  new `pipeline_version` (a rebuild into the same tables, ADR 6 and 8). Elsewhere they
  need a migration by hand, recorded in an ADR.
- The DDL parser expects one column per line, which the DDL format test enforces.

## Consequences

- Adding a nullable column is a DDL edit and a deploy. The next job run adds it.
- A column added to an existing table is null in old rows. Code reading it must
  allow for that.
- Columns that exist in the table but not in the DDL are left alone, so a removed
  column lingers on old targets until it is dropped by hand.
