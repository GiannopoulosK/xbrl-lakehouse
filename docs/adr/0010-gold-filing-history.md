# ADR 10: Gold filing history with dbt

**Status:** Accepted
**Date:** 2026-12-15

## Context

Gold must keep every filing's version of every value, show the latest and the
originally reported figure, and answer "what would a reader have used on date D".
ADR 1 chose dbt on the SQL warehouse for Gold.

## Decision

- **A dbt project in `dbt/`**, run by the job as a `dbt_task` on the warehouse after
  `silver_metrics`. The task builds its own profile from the warehouse, catalog and
  Gold schema; `dbt/profiles/` is only for local runs (`make dbt-build`). dbt runs
  through `uvx` locally, because dbt-databricks pins an older databricks-sdk than
  the project does.
- **`fct_financials_history`** (table): one row per entity, metric, period and
  filing from `silver.metric_values`, explicit nulls included. An annual period is
  identified by its end date, since Silver keeps only fiscal years.
  - `version_seq` orders the filings of a period by filing date; on the same day
    an amendment comes after its original, otherwise the higher accession number.
  - `value_changed` compares with the last earlier version that has a value: a
    null (not reported, or a conflict) is never a change, and neither is a value
    after only nulls, so it agrees with `is_revised`.
  - `is_primary_period` is true when the period ends on the filing's report date.
  - `fiscal_year_label` is the calendar year the period ends in, minus one for a
    52/53-week year ending in the first seven days of January. EDGAR's `fy` is
    never used.
- **`fct_financials`** (view): the highest `version_seq`, except that a null never
  replaces a value; with `original_value` and `is_revised`.
  **`fct_financials_original`** (view): the earliest filing whose own fiscal year it is.
- **`financials_as_of(D)`**: a SQL table function created by an `on-run-end` hook,
  filtering knowledge time only (`filed_date <= D`).
- **Dimensions:** `dim_company` (with the reporting standard taken from the
  taxonomy of the company's values), `dim_period`, and `dim_metric` as a seed that
  mirrors `CanonicalMetric`.
- Gold reads only the current `pipeline_version` (a dbt var).

## Consequences

- Fiscal labels follow the company's own naming for Apple (September) and Walmart
  (January). A retailer that names its year by the year it starts (Target's year
  ending 2025-02-01 is "fiscal 2024") would be one year off; such a company needs a
  per-entity offset.
- The history logic is covered by dbt unit tests, which need the warehouse; they run
  in every `dbt build`. Local Spark tests cover Silver only.
- `mart_company_comparison` (with EUR) is left for Phase 2, when there is a second
  currency.
