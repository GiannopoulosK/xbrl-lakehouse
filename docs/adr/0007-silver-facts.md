# ADR 7: Silver facts from Company Facts

**Status:** Accepted
**Date:** 2026-12-15

## Context

`silver.facts` holds the reported values that the metric mapping (steps 8 and 9) and
Gold build on. Its source is the EDGAR Company Facts file: one JSON document per
company, nested as taxonomy, concept, unit and a list of facts. Each fact has a period
(`start` and `end`, or only `end` for an instant), a value, and the filing that
reported it (`accn`, `form`, `filed`, `fy`, `fp`, and sometimes `frame`).

A later filing that reports the same period again, such as a comparative column in
the next 10-K, appears as a second fact with its own accession number. That is the
filing-history signal. Every new download lists every fact again.

## Options

| | Keep every fact | Keep 10-K facts of mapped concepts only |
|---|---|---|
| Rows (5 companies) | 123,443 | A few thousand |
| A new concept or form needed later | Already there | Rebuild from Bronze |
| Silver's role | What was reported | Partly an interpretation |

For the merge, the alternatives were insert-only, or updating a key's row when a newer
file has a different value.

## Decision

- **Every fact** of every taxonomy, concept, unit and form. Filtering is for the
  metric resolution in step 9.
- **Parsing.** `from_json` reads the document with taxonomies, concepts and units as
  `MAP`s, because their keys are data: hundreds of concept names that differ by company.
  Each level is exploded in turn, carrying the levels above it. Values are read straight
  into `DECIMAL(38,10)`.
- **Fact key.** SHA-256 of entity, taxonomy, concept, unit, period start (empty for an
  instant), period end and accession number, as the spec defines it, joined with `|`
  (`common.keys.KeyHash`, which builds `metric_value_key` the same way). Company
  Facts has no dimensions, so the key leaves them out. A data sets fact with
  dimensions (ADR 12) adds them as one more part; one without hashes as above. The
  accession number in the key keeps every filing's version of a value as its own row.
- **Insert only.** A filing does not change once filed, so a key keeps its first row. A
  newer file with a different value for an existing key does not overwrite it. That
  would be a data problem, which a quality rule will report (step 11). Within a batch,
  the row from the oldest file is kept, so provenance points at the first file that
  reported the fact.
- **EDGAR's labels are kept, not used.** `fy` and `fp` describe the filing, not the
  value: Apple's fiscal 2024 net income carries `fy` 2024, 2025 and 2026 in three 10-Ks.
  They are stored as `fiscal_year`, `fiscal_period` and `frame` for comparison only.
  Fiscal-year labels come from the period dates and the entity's fiscal year end.
- **A task of its own.** `silver_facts` runs next to `silver_submissions`, both after
  `bronze`, each with its own stream and checkpoint (`silver/v1/companyfacts`).

## Consequences

- First run in dev: 123,443 facts, 447 to 640 concepts per company. Every accession
  number joins to `silver.filings`. Second run: 0 inserted.
- 37,499 us-gaap periods are reported by more than one filing, 2,742 of them with
  different values: the revisions Gold will track.
- A fact reported twice in one filing with different values keeps one of them: the
  rows tie on run and file, so `SilverTable.one_per_key` orders them by their data
  columns (the smallest value first, nulls last). The choice is arbitrary but always
  the same, so a rebuild keeps the same value (fixed 2026-12-15; it used to depend on
  the order Spark read the rows in). None of the five fixtures has such a fact; a
  quality rule should count them.

## Findings (Phase 1 step 7)

Checked on the fixtures (`tests/spark/test_silver_facts.py`) and on the dev tables.

- **Per-fact fields.** A fact has a period, a value, a unit and its filing (`accn`,
  `form`, `filed`, `fy`, `fp`, sometimes `frame`). Company Facts has no `decimals`
  and no dimensions, and only standard taxonomies (us-gaap, dei, srt, ifrs-full):
  extension concepts are not in it. So values are compared exactly, and a value
  that a filer tags only with a custom concept needs the Financial Statement Data
  Sets (step 10).
- **A 10-K/A** appears as its own facts with `form` 10-K/A and its own accession
  number, next to the original's. GoPro's 10-K/A of 2026-10-19 restates FY2025:
  net income -93,487,000 in the 10-K and -92,645,000 in the 10-K/A. It also
  carries restated quarterly durations.
- **Comparatives** appear once per filing that shows them. Apple's FY2024 net
  income is in three 10-Ks, labelled `fy` 2024, 2025 and 2026. A 10-K also holds
  quarterly durations (Honeywell's has Q1 to Q4) and balance sheet dates of
  earlier years (from the equity statement).
- **Where revisions come from.** Of the 2,893 changes of value between
  consecutive filings of one us-gaap period in dev: 1,433 by a 10-Q, 1,291 by a
  10-K, 104 by a 10-K/A, 63 by a 10-Q/A and 2 by an 8-K. Only 154 of the 10-K
  changes come within 13 months of the period end: most are restated or
  reclassified comparatives in a later year's report, not amendments.
