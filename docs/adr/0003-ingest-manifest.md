# ADR 3: Ingest manifest and download state

**Status:** Accepted
**Date:** 2026-12-14

## Context

The downloader (`xbrl-ingest`) runs outside Databricks (ADR 2). It must record every file
it fetches in `ops.ingest_manifest`, with an `ingest_run_id`, and skip files whose
SHA-256 is already known. So it needs somewhere to write those records and somewhere to
read past state from.

`ops.ingest_manifest` is a Delta table. Code running outside Databricks can only write
to it through the SQL warehouse.

## Options

| | Insert rows through the SQL warehouse | Upload a manifest file per run |
|---|---|---|
| Writing | One SQL statement per run, over HTTP | One more file upload, the same call as the data files |
| Reading past state | `SELECT` from the table | List and read earlier manifest files in the volume |
| Needs the warehouse running | Yes, for every run, including cold starts | No |
| Gets into `ops.ingest_manifest` | Directly | The Bronze job loads the files, like any other landed file |
| Failure between upload and record | File landed, row missing | Same, narrowed by writing the manifest in a `finally` block |

A third option, a state file the downloader rewrites on each run, was rejected: it would
be the one mutable file in a volume that is otherwise write-once.

## Decision

The downloader writes one JSON Lines manifest per run, next to the data:

```
{landing_root}/edgar/{ingest_date}/{ingest_run_id}/{dataset}_{name}.json
{landing_root}/manifests/{ingest_date}/{ingest_run_id}.jsonl
```

- Each record holds the run ID, source, dataset, entity ID, source URL, landed path,
  SHA-256, size, HTTP `Last-Modified` (data.sec.gov sends none), fetch time, status
  and, for a failure, the error.
- **Skip rule:** a file is uploaded unless its SHA-256 equals the last *uploaded* hash
  from the same source URL. Unchanged files are still recorded, with
  status `unchanged` and no path, so each run lists everything it checked. A file that
  changes and later changes back is uploaded again, because it differs from the latest
  version.
- Past state comes from reading every earlier manifest in the volume. That is a few
  small files per day, which is fine for years at this scale.
- **Failures** (added 2026-12-15): a download that fails is recorded with status
  `failed`, the error, and no path, hash or size, so a company missing from a run
  shows in `ops.ingest_manifest` and not only in the run's log. A submissions document
  that downloads but cannot be read (so its history files are unknown) is kept as
  `uploaded` and also recorded as `failed` under the same URL; the next readable
  download of that URL clears it. The run moves on to the next file. Two errors stop the run instead: a 403, because every later request would
  be refused too, and a storage error, because the files could not be kept.
  `xbrl-ingest` then exits with status 3 after logging the run's counts and manifest.
- The manifest is written even when the run stops early, so the files it uploaded are
  still recorded. If that write fails too, the error that stopped the run is the one
  raised, with a note that the manifest is missing.
- Uploads use `overwrite=False`, so the volume refuses to replace an existing file.
- Bronze loads `manifests/` into `ops.ingest_manifest` (Phase 1 step 4).

Datasets for EDGAR are `submissions`, `submissions_history` and `companyfacts`. A
submissions document lists only the most recent filings (about 1,000). EDGAR puts older
ones in history files named under `filings.files`, which the downloader fetches too, so
`silver.filings` can describe every accession that Company Facts refers to. Walmart's
recent list starts in June 2023, for example, and 57 of the 77 accessions in its Company
Facts are older.

The spec's watermark (last seen filing per entity) is not needed yet. Submissions and
Company Facts are one file per company that holds every filing. Diffing at filing level
starts when the downloader fetches per-filing files: the Financial Statement Data Sets
(Phase 1 step 10) and ESEF filings (Phase 2).

## Consequences

- The downloader needs only the volume. The warehouse never has to be running for it.
- If a run crashes after an upload but before its manifest is written, the file sits in
  the volume with no record, and the next run uploads it again under a new path. Bronze
  should treat the manifest as the list of valid files, or dedupe on SHA-256.
- The `error` column was added to `ops.ingest_manifest` after the table existed on
  dev. Bronze adds it to an existing table on its next run (ADR 11). Manifests written
  before then have no `error` field, which reads as null.
- Manifests are readable with any JSON tool, so a run can be inspected without
  Databricks.
- Downloader dependencies (`httpx`, `pydantic-settings`) are main dependencies, so the
  wheel installs them on Databricks too, where they are unused. They are small. Move
  them to an optional `ingest` extra if job environments get slow or conflicts appear.
