# ADR 6: Silver loading

**Status:** Accepted
**Date:** 2026-12-14

## Context

Silver turns Bronze rows into typed tables. `silver.filings` (one row per filing) and
`silver.entities` (one row per company) come from the submissions files in
`bronze.edgar_submissions`. The spec asks for incremental, idempotent loads, a `MERGE`
on a key, provenance on every row, and a `pipeline_version` so a change to the logic
can rebuild Silver next to the old output.

A submissions file is a full snapshot of one company. Every new download lists all of
its earlier filings again. EDGAR does not say which filing an amendment amends.

## Options

| | Stream from the Bronze table, `MERGE` each batch | Rebuild from the latest file per company |
|---|---|---|
| Work per run | Only Bronze rows not yet seen | Every company, every run |
| As Bronze grows | Constant | Grows with the number of downloads kept |
| Idempotent | Checkpoint, plus a `MERGE` that ignores replays | Overwrite |
| Same pattern as step 6 (facts) | Yes | No: facts are too many to rebuild each run |

## Decision

- **Streaming `MERGE`.** The `silver_submissions` task reads `bronze.edgar_submissions` as a stream
  with its own checkpoint and `availableNow`, and merges each batch with
  `foreachBatch`.
  - Within a batch, `SilverTable.one_per_key` keeps one row per key, from the
    newest file.
  - The `MERGE` inserts new keys. It updates a row only when the source file is newer
    than the one the row came from and a data column differs.
  - Replaying a batch, or loading an unchanged newer copy, therefore changes nothing,
    and provenance keeps pointing at the first file that had the current values.
- **Keys.** `filings`: (`pipeline_version`, `entity_id`, `accession_number`), because a
  filing with co-registrants appears under each of their CIKs. `entities`:
  (`pipeline_version`, `entity_id`).
- **All forms.** `silver.filings` keeps every form, not only 10-K and 10-Q: Company Facts
  refers to others, and later steps filter.
- **Tables are defined in SQL.** Each table has a DDL file, `silver/sql/<table>.sql`,
  with every column's type and comment: the one definition of its columns, readable
  without Python. The task runs it as `CREATE TABLE IF NOT EXISTS`, with `{table}`
  replaced by the target's quoted name; open-source Spark 4.2 rejects the
  `IDENTIFIER(:table)` parameter form. `silver/tables.py` adds what DDL cannot say: the
  merge key and the columns another step fills. The `MERGE` reads its column list from
  the table, and a Spark test creates each table from its file and checks that the
  transform writes exactly those columns. Pydantic stays for Python structures (API
  payloads, config, results). The alternatives were Python-only definitions (a
  `StructType` wrapped in a model), which only Spark developers read easily, and Delta's
  `DeltaTable` builder, which is wordier than the SQL it replaces.
- **`pipeline_version`.** It is a constant in `SilverConfig`, so it changes with the
  code that it versions. It is the first column of every key and part of every
  checkpoint path (`silver/v1/...`). Bumping it makes the new version reload all of
  Bronze into rows next to the old ones.
- **`amends_accession` is derived.** For an amended periodic report (10-K, 10-Q and
  similar), it is the latest original with the same base form and report date, filed on
  or before the amendment. It is null for other forms: an insider can file several
  Form 4s on one day, so the report date does not identify what was amended. It is
  recomputed over the whole table after each run, because an amendment and its original
  can arrive in different files. In dev, all 9 amended 10-Ks link to the 10-K for the
  same period filed weeks before, except one from 1994 whose original is not on EDGAR.
- **Run counts come from the Delta history.** On serverless the stream's progress counts
  were wrong (5 rows reported, 13 processed), and code inside `foreachBatch` can neither
  return values nor log to the task output. The task sums `numTargetRowsInserted` and
  `numTargetRowsUpdated` of the merges it ran instead.
- **Local tests use Delta.** `delta-spark` 4.4.1 supports Spark up to 4.2.0, so the dev
  pin for `pyspark` moved from 4.2.1 to 4.2.0, the version serverless env 5 runs. The
  tests run the real `MERGE`s and stream on the fixtures, including a later download
  with one new and one changed filing.

## Consequences

- First run in dev: 18,030 filings and 5 entities. Second run: 0 inserted, 0 updated.
- A rebuild from Bronze loads every download in one batch, so a filings or entities
  row points at the newest file that has its values, where loading run by run keeps
  the first. Only the provenance columns differ: the 2026-12-16 dev rebuild matched the
  incremental tables in every data column (983 filings and 1 entity with other
  provenance), and Gold exactly.
- Each `pipeline_version` keeps its rows until they are deleted on purpose. Readers must
  filter on the current version; Gold will do it in one place.
- `fiscal_year_end` is EDGAR's current value. For 52/53-week years (Apple: `0925` now)
  it moves by a few days each year, so fiscal-year labels must allow for that.
- Entity attributes are the latest values only. Former names are kept as a list.
- The local Delta jars come from Maven Central on the first test run, outside `uv.lock`.
