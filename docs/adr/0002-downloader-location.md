# ADR 2: Downloader location

**Status:** Accepted
**Date:** 2026-12-14

## Context

The downloader (`xbrl-ingest`) fetches filings from SEC EDGAR and filings.xbrl.org and
puts them in the landing volume. The spec placed it outside Databricks because Free
Edition restricts outbound internet access. It also said to record an ADR if spike
check 1 showed the sources were reachable from serverless compute.

They were. A serverless job fetched both sources (check 1), and uploads to the volume
from a laptop and from GitHub Actions also worked, with matching hashes (check 2). Both
placements are possible.

## Options

| | In a Databricks job | Outside (GitHub Actions and local CLI) |
|---|---|---|
| Writing to the volume | Direct | Upload through the SDK; about 24 MB/s from Actions |
| Scheduling | Databricks Jobs, with the rest of the pipeline | Actions cron, plus a trigger for the Databricks job |
| Compute | Serverless quota, mostly spent waiting on the 10 requests/s SEC limit | Free Actions minutes |
| Development | Deploy and run to test | A plain CLI, run and debugged locally |
| Network access | Depends on an allowance the docs do not promise | Unrestricted |

## Decision

The downloader runs outside Databricks: as a CLI locally, and on a schedule in GitHub
Actions. At the end of a scheduled run, the workflow triggers the Databricks processing
job, so ingestion and processing run as one chain.

**Not built yet** (2026-12-15): the scheduled workflow is planned for Phase 3
(scheduled incremental runs). Until then the downloader runs by hand (`make ingest`),
and the Databricks job is started separately (`make run`).

Reasons:

- Free Edition documents outbound access as limited to trusted domains. That both
  sources are reachable today is observed, not promised, and could change without
  notice.
- Rate-limited downloading is mostly waiting. Running it on serverless spends quota and
  one of the 5 concurrent task slots on that waiting.
- A local CLI is faster to develop and test against frozen fixtures than a deployed job.
- Uploading from Actions is proven and fast enough for this data volume.

## Consequences

- Every file goes to a new path:
  `/Volumes/xbrl_lakehouse/landing/raw_files/{source}/{ingest_date}/{ingest_run_id}/{file}`.
  Nothing is overwritten. Auto Loader ignores changed files (check 3), so an updated
  Company Facts file written over an old one would never reach Bronze. The run ID
  extends the spec's `{source}/{ingest_date}/` layout to cover repeat runs on one day.
- The SHA-256 skip in the spec still applies, so unchanged files are not uploaded again.
- EDGAR requires a `name email` User-Agent, which comes from configuration, not code.
  filings.xbrl.org once took 17 s to answer, so timeouts and retries must allow for
  that.
- The scheduled workflow needs `DATABRICKS_HOST` and `DATABRICKS_TOKEN` secrets, which
  already exist. Token expiry stops ingestion until the token is rotated.
- Revisit if Databricks documents that these domains are allowed, or if Actions limits
  get in the way. Moving the downloader into a job would then only change where the CLI
  runs, not its code.
