# ADR 9: Quality rule framework

**Status:** Accepted
**Date:** 2026-12-15

## Context

The spec lists hard rules (quarantine the row or block the value) and warnings (flag
only), in Silver and Gold, and asks that every outcome be written to
`ops.dq_results` with rule ID, layer, count and run ID. ADR 1 noted that Free Edition
allows one active Lakeflow pipeline per type, which rules out pipeline expectations
for more than one job.

## Options

| | PySpark rules in the package (Silver) and dbt tests (Gold) | Lakeflow expectations | Great Expectations or similar |
|---|---|---|---|
| Runs where the data is shaped | Yes | Only inside a Lakeflow pipeline | Extra step |
| Tested locally | pytest on fixtures; dbt unit tests | No | Partly |
| Free Edition limits | None | One pipeline per type | None |
| New dependency | No | No | Yes |

## Decision

- **Silver rules** live in `src/xbrl_lakehouse/quality/`. A `Rule` is a `RuleSpec`
  (ID, layer, severity, table, description) and a check: the condition a row fails
  and the reason in words. `Rule.failing(df)` returns the failing rows, for tests;
  `QualityRunner.apply` applies a list of rules in one projection, quarantining a
  row once, under the first rule it fails. Rules on candidate facts:
  `unreadable_value` (added 2026-12-15: a value that was not a number or did not fit
  `DECIMAL(38,10)`, which the parser now reads as null instead of failing the
  document), `non_currency_unit`, `wrong_period_type`, `period_end_before_start`,
  `implausible_period`, and `total_equity_below_parent` (added 2026-12-17: some
  filers tag accumulated other comprehensive income as equity including
  non-controlling interests; the fact is quarantined and the parent's equity is
  used, unless the filing's non-controlling interests make up the difference) and
  `nonpositive_total` (added 2026-12-18: total assets or the balance sheet total
  of zero or less), and `net_income_not_verified` (added 2026-12-18: income
  available to common stockholders stands in for net income only where
  `ProfitLoss` less the non-controlling interests' share confirms it; it is
  checked only in a filing without `NetIncomeLoss`, where it would be used). The
  resolution adds `conflicting_values` (hard) and
  `metric_not_reported` and `report_without_own_year` (warnings).
- **Bronze rules** (added 2026-12-15, `bronze/rules.py`) are warnings only: Bronze
  never blocks a file (ADR 5). After each load the Bronze task runs them over the whole
  Bronze and manifest tables, counts failures with `QualityRunner.count`, logs a few
  example rows per failing rule, and appends the counts to `ops.dq_results` with the
  job run ID. On each landed file, joined to its manifest upload record:
  `file_without_manifest_record`, `file_hash_mismatch`, `content_not_utf8`,
  `path_outside_layout`. On manifest records: `manifest_unexpected_fields` (rescued
  data) and `uploaded_file_not_loaded`. On the latest record of each file the
  downloader tried: `latest_download_failed`, so a file that failed once and was
  fetched later stops counting.
- **Gold checks are dbt tests**: generic tests (unique, not_null, relationships,
  accepted_values), unit tests of the history logic, and singular tests for the
  balance-sheet total (error), the accounting equation, equity without
  non-controlling interests, negative revenue or assets, and a change of mapped
  concept between years (warnings). `total_equity_plausible` (error, added
  2026-12-17) fails the job on a total equity that cannot be right: it is off by more
  than 10% of assets, or far from what was first reported for the same date.
- **`ops.dq_results`** gets one row per rule per run, from both: the metrics task
  appends the Silver rules with the job run ID, and a dbt `on-run-end` hook appends
  every data test with its status and failure count. The hook runs before the one
  that creates `financials_as_of`, and only logs the results on a target where
  `ops.dq_results` does not exist yet (the metrics task creates it).
- The Company Facts parser already drops a fact without key fields, so the spec's
  "fact key fields present" rule has nothing to catch after it. The parser's
  filter is the rule.

## Consequences

- Adding a rule is a method and a `Rule` entry, plus a test.
- The rules run on candidate facts only, not on all 125,000 facts. A bad fact of an
  unmapped concept is not reported.
- dbt's `failures` for a test that errors is unknown; it is recorded as -1 with the
  status in the description.
- Bronze counts are of the whole tables, not of the run's new rows: they state where
  things stand (a file still missing), and repeat from run to run until it is fixed.
- Still open (features.txt): a fact key whose value differs between downloads.
