# ADR 5: Bronze loading

**Status:** Accepted
**Date:** 2026-12-14

## Context

Bronze turns landed files into tables. The spec's contract is that each file loads once
and a re-run loads nothing new, and that unexpected fields go to a rescue column instead
of failing the load. Spike check 3 showed Auto Loader with an `availableNow` trigger
meets that contract on serverless.

The landed files are whole JSON documents of 0.1 to 5 MB each: one submissions file,
any history files and one Company Facts file per company per changed download (ADR 3).
The manifest files are JSON Lines, one record per file checked.

## Options

For the EDGAR files:

| | `binaryFile`: one row per file | `json`: parsed by Auto Loader |
|---|---|---|
| Row | Path, size, SHA-256, full text | One row per document, with inferred nested columns |
| Schema | Fixed | Inferred and evolving. Company Facts has thousands of concept keys, which become columns |
| Hash of the exact bytes | Yes, computed by Spark | No, the bytes are gone after parsing |
| Parsing | Silver, with `from_json` into `MAP` types (spike check 4) | Split between Auto Loader and Silver |

For files missing from a manifest, Bronze could load only the files a manifest lists,
or load every file and leave the check to the quality rules.

## Decision

- Three Auto Loader streams, run one after another by the `bronze` task of the pipeline
  job, each with its own checkpoint in the target's `ops.checkpoints` volume:

  | Stream | Files | Table |
  |---|---|---|
  | `ingest_manifest` | `manifests/*/*.jsonl`, explicit schema, `_rescued_data` | `ops.ingest_manifest` |
  | `edgar_companyfacts` | `edgar/*/*/companyfacts_*.json`, `binaryFile` | `bronze.edgar_companyfacts` |
  | `edgar_submissions` | `edgar/*/*/submissions_*.json`, `binaryFile` | `bronze.edgar_submissions` |

- EDGAR rows keep the file whole: `file_path`, `dataset`, `entity_id`, `ingest_date`,
  `ingest_run_id` (parsed from the path), `size_bytes`, `sha256`, `content` (the text),
  `file_modified_at`, `loaded_at`. History files share the submissions table and are
  told apart by `dataset`.
- The source URL is not copied into Bronze. It is in `ops.ingest_manifest`, and Bronze
  rows join to it on `file_path = path`.
- Every landed file is loaded, whether or not a manifest lists it. A file without a
  manifest record, or with a different hash, is reported by a quality rule (ADR 9:
  `file_without_manifest_record`, `file_hash_mismatch`) rather than dropped silently.
- Nothing in a file stops the load. A path outside the layout gives null parts, and a
  file that is not valid UTF-8 gives a null `content` but keeps its hash. A file that
  failed the load would be retried on every run and block every file after it.
- The transforms are static methods of `BronzeLoader`, tested locally on files the real
  downloader writes from the fixtures. A local test also runs the streams with Spark's
  own file source in place of Auto Loader, to check that a second run loads nothing.
- Each table is defined by a DDL file in `bronze/sql/`, including `ops.ingest_manifest`,
  because Bronze code writes it (ADR 6 has the convention). Each stream creates its
  table from the file before it starts. Only `file_path`, `sha256` and `manifest_path`
  are `NOT NULL`, because Spark always fills them; any other constraint could stop the
  load on a bad file.

## Consequences

- Deleting a stream's checkpoint folder reloads all of its files on the next run and
  duplicates rows. A full Bronze rebuild means dropping the table and its checkpoint
  together.
- Bronze stores each document in full: about 20 MB for one download of the five
  slice companies. Only changed files land again (ADR 3), and Silver reads only new
  rows.
- Changing a Bronze table's columns needs a migration or a rebuild, because the
  streams append without schema merging. A rebuild drops the table and its checkpoint,
  and resets the Silver checkpoints: a Delta stream stops when its source table is
  recreated. Silver then reads every Bronze row again and its `MERGE` changes nothing,
  as the dev rebuild on 2026-12-15 showed (18 files reloaded, 0 Silver rows changed).

- The rows each stream appended are read from the table history (the `numOutputRows`
  of its `STREAMING UPDATE` commits), not from the stream's progress, which ADR 6 found
  wrong on serverless. Silver counts its MERGEs the same way (`common/delta.py`).

First runs in dev: 18 files and 18 manifest records, then 0 and 0. Every file
matched its manifest record by path, size and SHA-256.
