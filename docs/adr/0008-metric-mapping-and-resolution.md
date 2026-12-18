# ADR 8: Metric mapping and resolution

**Status:** Accepted
**Date:** 2026-12-15

## Context

`silver.facts` holds every reported value under its taxonomy concept. Gold compares
eight canonical metrics (revenue, operating income, net income, total assets,
total liabilities, cash, total equity, and the balance-sheet total), so a concept
has to be chosen for each metric, company, period and filing, by a rule anyone can
re-run and audit. The spec defines the mapping fields and the resolution rule.

## Options

| | Mapping CSV in the package, loaded by the metrics task | dbt seed | Table edited by hand |
|---|---|---|---|
| Versioned with the code | Yes | Yes | No |
| Validated before use | Pydantic, in unit tests and at load | dbt tests, at build | No |
| Used by Silver (where the spec resolves) | Directly | Gold would have to run first | Yes |

For the resolution: rebuild `silver.metric_values` in full on every run, or merge
the changes.

## Decision

- **Mapping v1** is `src/xbrl_lakehouse/silver/mapping/metric_mapping.csv`: 12
  us-gaap rows covering the eight metrics; v2 adds two Exxon rows and v3 a third,
  with a dimension member (see Consequences). `MetricMappingRow` validates each row
  (the ID is `metric:taxonomy:concept[:entity[:dimensions]]`, the period type is
  the metric's, an extension concept or a dimension member is company-specific) and `MetricMapping` the whole file (one version, one
  row per metric, entity and priority). The task writes it to
  `silver.metric_mapping`, replacing the rows of its version.
- **Concepts were chosen from the data** (dev, 10-K facts, 5 companies):
  - revenue: `Revenues` (1), `RevenueFromContractWithCustomerExcludingAssessedTax`
    (2), the including-tax variant (3, medium), `SalesRevenueNet` (4, medium, up to
    2018). Walmart reports both 1 and 2; Apple and Honeywell only 2.
  - total equity: `StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest`
    (1), `StockholdersEquity` (2, medium). Apple and GoPro report only the second.
  - `ProfitLoss` is not mapped to net income, and `Cash` (excluding equivalents) is
    not mapped to cash.
- **Resolution** (`MetricResolver`), per entity, metric, period and filing:
  1. Only 10-K, 10-K/A, 10-KT and 10-KT/A facts for a fiscal year: durations of
     335 to 395 days, and instants on the end date of such a duration. Durations
     that end before they start are kept too, so the hard rule
     `period_end_before_start` quarantines them (before 2026-12-15 this filter
     dropped them and the rule never fired). Other short durations (quarters,
     half years) are left out without a count: a 10-K carries many of them.
  2. Candidates: facts of mapped concepts, honouring entity scope and valid years.
     A company-specific row replaces the global rows of its metric: where one
     applies to an entity and year, no global row of that metric does, even when
     the company's concept is not reported that year (then the metric is
     `not_reported`, not the global concept's value). Priorities are compared
     only within the rows that apply. Hard quality rules quarantine bad
     candidates first (ADR 9).
  3. The lowest priority present wins, with the mapping's sign applied.
  4. One value at that priority: the metric value. Several (for example two
     currencies): a conflict, a null with reason `conflict`, and the facts go to
     `silver.facts_quarantine`. Without `decimals`, values are compared exactly.
  5. `total_liabilities` is derived as `liabilities_and_equity - total_equity`
     when a filing has no `total_liabilities` row, flagged `is_derived` with medium
     confidence and `derived_from` naming the two mapping rows.
  6. Every metric of every original 10-K, for its own fiscal year end, that is
     still missing is an explicit null with reason `not_reported`. Amendments are
     not expected to be complete: one may add only Part III; but the first
     amendment with facts counts when the original has none (added 2026-12-18:
     Capital One filed its FY2010 10-K without XBRL and a 10-K/A with it). Never
     zero. Only
     reports with annual facts ending on their report date count (added
     2026-12-15): a short transition-period 10-KT has only prior-year comparatives
     and got false nulls at a date that is no year end. A 10-K without such facts
     (its report date is not its facts' period end) is counted by the warning
     `report_without_own_year` instead.
- **A full rebuild per pipeline version**, in its own task `silver_metrics` after
  both Silver streams. The inputs are small (about 125,000 facts), any mapping
  change touches any value, and a replay writes the same rows. The tables are
  overwritten with `replaceWhere pipeline_version = N`.
- `unmapped_concept` (the spec's second null reason) needs the Financial Statement
  Data Sets, which are step 10. Until then a missing metric is `not_reported`.

## Consequences

- A mapping change is a CSV edit, a version bump and a rerun; earlier versions stay
  in `silver.metric_mapping`. A unit test pins the CSV's SHA-256 per version, so an
  edit without a bump fails CI instead of rewriting the stored rows of that version.
- Exxon reports no operating income subtotal, so its `operating_income` is null.
  Honeywell reports no total liabilities line, so its `total_liabilities` is derived.
- Exxon's revenue is its "Sales and other operating revenue" line (decided
  2026-12-15). What Exxon tags as `Revenues` changed: the sales line in its 10-Ks
  up to FY2018, "Total revenues and other income" (which includes equity-affiliate
  and other income) from FY2019 on. Mapping v2 (2026-12-16) adds two Exxon rows that
  replace the global revenue rows: `RevenueFromContractWithCustomerExcludingAssessedTax`
  first, the sales line in the FY2019-FY2021 10-Ks, then `Revenues` for periods up
  to 2018. From the FY2022 10-K on the sales line is tagged only as `Revenues` with
  a `ProductOrService` dimension, which Company Facts leaves out, so FY2022 on was a
  `not_reported` null. Mapping v3 adds a low-confidence Exxon row for `Revenues`
  with `ProductOrService=SalesAndOtherOperatingRevenue`, at priority 3, from the
  Financial Statement Data Sets (ADR 12).
- Plans stay small only because the inputs are tables: each step reads its input
  more than once, and the rules run in one projection (ADR 9).
- Mapping v5 (2026-12-17) adds company rows for 16 companies, found after the first
  50 S&P 500 companies were added:
  - Net income: `NetIncomeLossAvailableToCommonStockholdersBasic` as a second choice
    for seven companies whose 10-Ks leave out `NetIncomeLoss`. It is not a global row:
    where both are reported it differs at 34 of the first 100 companies, by up to
    25% at JPMorgan, because of preferred dividends.
  - Cash: the concept of each company's balance sheet line, for eight companies,
    checked against the published statement or the next 10-Qs. The total with
    restricted cash is not a global row either: at Arthur J. Gallagher it includes
    clients' money. A row for that total is limited to the years it is the balance
    sheet line: a later 10-K often states an older year only in its cash flow
    statement, and that value would replace the right one.
  - Total equity: the parent's equity for Agilent, ADP and Allstate in years where a
    10-K states another figure as the total (ADR 9, `total_equity_below_parent`).
- Mapping v6 (2026-12-18), after 150 companies: a global row for
  `NetIncomeLossAvailableToCommonStockholdersBasic` at priority 3, used only where a
  10-K has no `NetIncomeLoss` and the value equals `ProfitLoss` less the
  non-controlling interests' share, within 0.1% (ADR 9, `net_income_not_verified`).
  Of the filings without `NetIncomeLoss` among the first 150 companies, the check
  confirms every one for 15 companies and rejects those with preferred dividends or
  participating securities (Broadcom, Cboe). It replaces the v5 company rows of
  Ameren, AEP, American Tower, Aon and Caterpillar. APA and Target keep theirs: the
  check cannot confirm them (no `ProfitLoss` at Target). Cash company rows for eight
  more companies, each checked against its balance sheet; Chubb and Berkshire
  Hathaway at low confidence, as their only total includes restricted cash.
