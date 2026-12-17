# ADR 16: Renaming the filing date and source file columns

**Status:** Accepted
**Date:** 2026-12-17

## Context

Two columns had different names for the same thing in different tables:

- **The date a filing became public.** silver.filings called it `filing_date` and
  `filing_date_source`. silver.facts, silver.metric_values and Gold call it
  `filed_date` and `filed_date_source`, as the spec does. Gold renamed it in
  `fct_financials_history`.
- **The landed file a row was parsed from.** The manifest calls it `path`, Bronze
  `file_path`, Silver `source_file_path`, and Gold `source_file_uri`, the spec's
  name. The lineage notebook joined `b.file_path = h.source_file_uri`. The value is
  a volume path (`/Volumes/...`), not a URI.

Renaming is cheap only now. Only the dev target has data, and Silver rebuilds from
Bronze in about six minutes (README, Rebuilding from Bronze). Once the universe grows
to 50 companies and the demo target exists, a rename becomes a migration on two
targets.

ADR 11 adds missing DDL columns automatically but does not handle renames. On a table
that already exists, the new name would arrive as an extra empty column, next to the
old one.

## Options

For the file column:

| | `source_file_uri` everywhere (the spec) | `source_file_path` everywhere |
|---|---|---|
| Matches the spec | Yes | No |
| Says what the value is | No: it is a path | Yes |
| Columns to rename | Every Silver table | One Gold column |

For applying the renames to dev:

| | New `pipeline_version` | Drop Silver and rebuild from Bronze |
|---|---|---|
| Old rows kept | Yes, under the old version, with the old column also there | No |
| Old column left in the table | Yes | No |
| Effort | A version bump and mapping rows for the new version | Drop the tables and the Silver checkpoints, then run the job |

## Decision

- silver.filings uses `filed_date` and `filed_date_source`, as the rest of Silver,
  Gold and the spec do. The values stay the same, including `edgar_filing_date`,
  which names EDGAR's field.
- Gold uses `source_file_path`, Silver's name. This departs from the spec's
  `source_file_uri`.
- Bronze keeps `file_path`, and the manifest keeps `path`. Renaming the manifest's
  JSON field would push every manifest already written into `_rescued_data`.
- Dev's Silver tables and checkpoints are dropped and rebuilt from Bronze, without a
  new `pipeline_version`. Nothing outside the project reads them. dbt replaces the
  Gold tables on every run.

## Consequences

- A landed file is `path` in the manifest, `file_path` in Bronze and
  `source_file_path` in Silver and Gold. A join between layers names both sides.
- As in any rebuild (ADR 6), a Silver row that arrived in more than one download
  may now carry the provenance of another copy. The values in Silver and Gold do
  not change.
- A later rename follows ADR 11: a new `pipeline_version`, or a migration by hand
  recorded in an ADR.
