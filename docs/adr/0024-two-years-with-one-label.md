# ADR 24: Two fiscal years with one label

**Status:** Accepted
**Date:** 2026-12-17

## Context

Gold labels a year by its end date (ADR 10, ADR 17), and the comparison has one value
per company, metric and fiscal year. Archer Daniels Midland moved its year end from
June to December in 2012. It reports two full years that end in 2012: July 2011 to
June 2012, and January to December 2012, which it restated for comparison. Both are
FY2012. The uniqueness test on `mart_company_comparison` failed the job.

More of the S&P 500 will have changed their year end.

## Options

| | Keep the later year in the comparison | Another label for one of them | Exclude the company's year |
|---|---|---|---|
| One value per company and year | Yes | Yes | Yes |
| Lines up with the years around it | Yes: the years that follow end in December too | One label is no longer a year | A gap |
| Loses | The earlier year, in the comparison only | Nothing | Both |

## Decision

- `mart_company_comparison` and `dim_period` take the year that ends last, for every
  metric of the company: one year's revenue is never set beside another's cash, even
  where the later year lacks a metric.
- `fct_financials_history`, `fct_financials` and `rpt_mapping_coverage` keep both
  years. They are keyed by period end, so nothing is ambiguous there.

## Consequences

- The earlier year has no EUR rate in the API, which reads rates from the comparison.
- The overlap (half of 2012 for ADM) is not marked. A reader sees it from the dates.
