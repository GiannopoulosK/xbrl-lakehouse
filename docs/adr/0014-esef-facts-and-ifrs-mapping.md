# ADR 14: ESEF facts in Silver and the IFRS mapping (mapping v4)

**Status:** Accepted
**Date:** 2026-12-16

## Context

The downloader lands one xBRL-JSON report per EU company and fiscal year, and the
yearly index files of filings.xbrl.org (ADR 13). Silver and the metrics so far
assume EDGAR: CIKs, accession numbers, 10-K forms, us-gaap concepts, USD. The five
EU companies report in EUR, DKK and USD under IFRS, and three of their reports
need a company-specific decision:

- TotalEnergies and Heineken report two revenue figures: an ifrs-full one
  (`RevenueFromContractsWithCustomers`, `Revenue`) and a smaller one net of excise
  taxes, in an extension concept
  (`tot:RevenueFromContractsWithCustomersExcludingExciseTax`,
  `heia:RevenueLessExciseTaxExpense`): 214,550M against 195,610M USD and 35,955M
  against 29,821M EUR for FY2024.
- Novo Nordisk tags its net profit only as `ProfitLoss`, which includes
  non-controlling interests; it reports none.
- Carlsberg has no `ProfitLossFromOperatingActivities`, only operating profit
  before special items (`CAR:ProfitLossFromOperatingActivitiesBeforeSpecialItems`).
- TotalEnergies has no operating profit line; KONE, Heineken and TotalEnergies
  have no total liabilities line.

## Options

Revenue of an excise payer:

| | Net of excise taxes (company rows) | As the ifrs-full concept reports it |
|---|---|---|
| Comparable across beer, energy and other filers | Yes | No: excise taxes inflate revenue |
| Concept | The filer's extension concept, low confidence | Standard |
| Matches what the companies call revenue | Yes (their headline figure) | No |

Currency in Gold: the reporting currency with a currency code, or EUR through ECB
rates. Converting needs the rates and a rule per metric (average for durations,
closing for instants); the plan puts it in a later step.

## Decision

- **A fourth Silver stream, `esef`,** over `bronze.esef_xbrl_json`. Each batch is
  widened with the report's entry in the newest copy of each index file. It writes
  facts, filings and entities, so its task runs after `silver_submissions` and
  `silver_fsds`.
- **Facts.** Numeric facts only (with a unit), of the report's own entity. The
  filing ID is the accession number and the LEI the entity. A period end at
  midnight is exclusive in xBRL-JSON and moves back a day. A concept's taxonomy is
  told by its namespace: `ifrs-full`, `esef_cor`, or `ext` for the filer's own.
  Prefixes are dropped from concepts, units (`EUR`, `EUR/shares`) and dimensions,
  which are written `Axis=Member;...`, sorted by axis. A fact without dimensions
  hashes as a Company Facts fact does. Facts stated twice in a report share a key.
- **Filings.** Form `ESEF annual report`, never an amendment. `filing_date` is the
  publication date the site records, else the date it added the filing; a new
  column, `filing_date_source`, says which (`edgar_filing_date` for EDGAR). Gold's
  `filed_date_source` reads it.
- **Entities.** The LEI, and the name from the index. No country: the index's
  country is where a copy was filed (TotalEnergies' English copy is filed in GB).
- **Metrics.** The ESEF form counts as an annual report. Mapping v4 adds a global
  ifrs-full row for every metric, and company rows: TotalEnergies' and Heineken's
  revenue net of excise taxes (extension concepts, low confidence), and Novo
  Nordisk's `ProfitLoss` as net income (medium, valid while it has no
  non-controlling interests). Carlsberg's and TotalEnergies' operating income is
  `not_reported`: an adjusted line is never mapped. Mapping rows may be scoped to
  an LEI.
- **Currency.** Values stay in the reporting currency, with its code. EUR
  conversion waits for the ECB rates step.

## Consequences

- Gold compares companies only within a currency until the EUR mart exists.
- The excise rows quote no statement labels: xBRL-JSON has none, and the labels
  have not been checked against the PDF statements yet (manual check).
- Entities of ESEF filers have no ticker or country in Silver; `dim_company` shows
  them null. (Since ADR 19, it takes both from the universe.)
- A report missing from every index file still loads, with no filing date; Gold's
  `filed_date` test then fails, which flags it.
