# ADR 17: Fiscal-year labels per company

**Status:** Accepted
**Date:** 2026-12-17

## Context

Gold labels each period with a fiscal year (ADR 10): the calendar year the period
ends in, minus one for a 52/53-week year ending in the first seven days of
January. That matches how Apple (September) and Walmart (January: the year ending
2026-01-31 is its fiscal 2026) name their years.

Some companies name a year after the year it starts in. Target's year ending
2025-02-01 is its fiscal 2024; Home Depot and Lowe's do the same. Best Buy and
Walmart, with the same year ends, use the year it ends in. The year end does not
tell the two apart, so the larger universe needs a per-company setting before such
a company joins it.

EDGAR states a year in each fact (`fy`, from the filing's DocumentFiscalYearFocus).
On dev it is not reliable enough to set the label:

- Walmart's 10-Ks filed up to 2014 state each year one lower than Walmart names it
  (the year ending 2013-01-31, fiscal 2013, as 2012). Later ones agree.
- In the Financial Statement Data Sets rows, Walmart's 10-Ks of 2023 to 2025
  state the year before, while their Company Facts rows state the right one.
- Honeywell's 10-K for 2021 states 2020.

## Options

| | Infer from EDGAR's `fy` | State it per company |
|---|---|---|
| Work when adding a company | None | One line, for the few that name by start |
| Wrong when | EDGAR's `fy` is wrong for the filings that decide | The setting is forgotten |
| ESEF companies | No `fy`: needs a setting anyway | Same setting |
| Visible to a reviewer | No: a computed value | Yes: in `config/universe.toml` |

Where the setting lives for dbt, which cannot read the TOML file:

| | dbt seed, checked against the universe | dbt var | Silver table written from the universe |
|---|---|---|---|
| In the warehouse, with lineage and docs | Yes | No | Yes |
| Extra code | A unit test | A unit test | A writer, DDL and a job step |

## Decision

- `fiscal_year_named_by` in `config/universe.toml`, `end` (the default) or
  `start`, for EDGAR and ESEF companies alike.
- The dbt seed `fiscal_year_naming` lists the companies named by start.
  `tests/unit/test_dbt_project.py` checks that it matches the universe. (Since ADR 19,
  a column of the seed `companies`.)
- `fiscal_year_label(period_end, named_by)`:
  - `end`: unchanged, `year(period_end - 7 days)`.
  - `start`: the year of `period_end - 12 months + 8 days`, the start of the
    year moved a week later, so that a 52/53-week year starting in the last days
    of December belongs to the year after. It uses the end date, so a balance
    sheet date gets the same label as the year it closes.
- EDGAR's `fy` is a check, not an input. The warning test
  `fiscal_year_label_matches_edgar` compares each EDGAR company's label for its
  latest 10-K with the year that 10-K's Company Facts rows state. The latest
  only, because the older filings and the data sets' rows are often a year off.

## Consequences

- Adding a company that names its years by start takes two lines: one in the
  universe, one in the seed. If the seed is forgotten, the unit test fails. If
  both are forgotten, the Gold warning fires on the next run.
- No company in the 10-company slice names its years by start, so Gold's labels do
  not change. The seed is empty except for its header.
- An ESEF company has no `fy` to compare with, so a wrong setting there is not
  caught.
