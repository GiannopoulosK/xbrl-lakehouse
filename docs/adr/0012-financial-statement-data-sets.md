# ADR 12: Financial Statement Data Sets for what Company Facts leaves out

**Status:** Accepted
**Date:** 2026-12-16

## Context

Company Facts holds only standard-taxonomy facts without dimensions (ADR 7). The
plan's step 10 fetches the SEC Financial Statement Data Sets (FSDS) for metrics it
cannot resolve. A spike on the 2010q1, 2022q1 and 2025q1 quarters found:

- **Exxon revenue.** Exxon's "Sales and other operating revenue" is `Revenues` in its
  10-Ks up to FY2018, `RevenueFromContractWithCustomerExcludingAssessedTax` in the
  FY2019-FY2021 10-Ks, and from the FY2022 10-K on only `Revenues` with the dimension
  `ProductOrService=SalesAndOtherOperatingRevenue` (339,247M for 2024), while plain
  `Revenues` is the total (ADR 8). The FY2009 10-K uses a custom concept.
- **Honeywell operating income.** No 10-K checked (FY2009, FY2021, FY2024) has an
  operating income line on the income statement, so its nulls are not a mapping gap.
  The `OperatingIncomeLoss` values from the FY2024 10-K on are not in FSDS either:
  they come from outside the primary statements. They are kept.
- A quarter ZIP holds every filer's filings of the quarter: 5 MB for 2010q1, 85 to
  128 MB from 2023, about 3.7 million `num.txt` lines. The SEC republishes old
  quarters (2010q1 was last modified in December 2024) and answers a conditional
  request with 304. The four files (sub, num, pre, tag) have the same columns in
  every quarter checked.

The spec says Gold uses only facts with no dimensions, the consolidated totals.

## Options

Which quarters to download:

| | Every quarter with an in-scope annual report (spec) | Quarters listed per company (plan) |
|---|---|---|
| Downloads | About 35 quarters, about 2.5 GB | 4 quarters today, about 450 MB |
| Picks up a new gap by itself | Yes | No: a reviewed list |
| Matches how gaps are fixed | Partly: a mapping row is reviewed anyway | Yes |

How Exxon's dimensional sales line enters:

| | A company-specific mapping row that names the dimension | Keep Gold dimension-free |
|---|---|---|
| Exxon revenue from FY2022 | The sales line | The total, or a null |
| Rule for every other company | Unchanged: global rows match facts without dimensions only | Unchanged |
| Review | The row names the exact member, low confidence, quoted label | None |

## Decision

- **Quarters are listed per company** in `config/universe.toml` (`fsds_quarters`),
  for the filings whose figures Company Facts leaves out. Exxon lists 2023q1-2026q1,
  the quarters of its FY2022-FY2025 10-Ks. A new 10-K's quarter is added when its
  data set is published, after the next quarter ends.
- **Download.** `SecClient.get_financial_statements` fetches a quarter from
  www.sec.gov (`SEC_FILES_BASE_URL`) through the same rate limiter. A quarter that
  was uploaded before is requested with `If-Modified-Since` its recorded
  `Last-Modified`; a 304 is recorded as `unchanged` with the earlier upload's hash,
  without downloading. A quarter two companies list is fetched once per run. Files
  land unchanged as `edgar/{date}/{run}/fsds_{quarter}.zip`, with dataset `fsds` in
  the manifest and the CIK of the first company that lists it.
- **Bronze.** `bronze.edgar_fsds` keeps one row per line: the ZIP, the file in it,
  the line number and the line unchanged, for each file's header and every line of
  a submission by a company the downloader fetches (the CIKs in the manifest), plus
  the custom tags of those submissions. The spec's one table for the four files;
  lines rather than columns, so a column the SEC adds is kept. Auto Loader cannot
  read inside a ZIP, so `FinancialStatementsLoader` reads each uploaded quarter not
  yet in the table on the driver, streaming its lines, and appends it in one write.
  The quality rule `uploaded_file_not_loaded` counts a loaded quarter; the
  landed-file rules (hash, UTF-8, layout) cover the JSON files only.
- **Silver.** A third Silver stream, `fsds`, adds to `silver.facts` only what
  Company Facts lacks: facts with dimensions and facts of custom concepts (taxonomy
  `ext`), never co-registrant rows. The dimensions are a new `dimensions` column,
  the `segments` field without its last `;`, and join the fact key (ADR 7). Each
  line is split by its file's header, so a column is found by name; a line with
  fewer fields is skipped. A batch reads its quarters' lines again from Bronze, as
  `num.txt` needs `sub.txt` for the entity, form and filing date. FSDS states a
  period as an end date and a number of quarters; the start is derived, exact for
  fiscal years that end on a month end. Labels come from `tag.txt` for custom
  concepts only, the tags Bronze keeps. The `silver_fsds` task runs after
  `silver_facts`, not beside it, as both merge into `silver.facts`.
- **Mapping.** A `dimensions` column (mapping v3). A fact matches a row only when
  their dimensions are equal, both null included: global rows take only totals. A
  row that names a member must be company-specific and low confidence, has the
  member in its `mapping_id`, and quotes the statement line in its rationale; the
  mapping validation refuses anything else. Exxon's
  `ProductOrService=SalesAndOtherOperatingRevenue` row is the only one. The fiscal
  year ends that decide which instants are annual still come from facts without
  dimensions. `dimensions` is carried to `silver.metric_values`,
  `silver.facts_quarantine` and Gold, and the coverage report counts a new member of
  the same concept as a concept change. This departs from the spec, which keeps Gold
  to facts without dimensions: here only a reviewed company row may use one.

## Consequences

- Exxon revenue from FY2022 is its sales line (339,247M for 2024) once the data
  sets quarters are loaded; without them it is a `not_reported` null, as in mapping
  v2. Its 2022 value replaces a null, which the Gold diff for v3 should show.
- The universe file must be updated once a year per listed company; the coverage
  report shows a gap that is missed.
- Bronze does not check a quarter's hash against the manifest after loading; the
  loader records the hash of the file it read.
- A 52/53-week filer that needs FSDS would need the period start from its Company
  Facts facts instead of the derived one.
