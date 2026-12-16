# Validation log: EU slice

Every value of the EU slice (ESEF, ADR 13 and 14), to check by hand against the
published annual reports. The rows were generated from `gold.fct_financials` on dev
(2026-12-16, mapping v4, pipeline v1), for fiscal years 2024 and 2025. Values are in
millions of each company's reporting currency, rounded to one decimal; Gold has no
EUR conversion yet.

How to check a row: open the filing link (the filings.xbrl.org viewer of the
report), find the line on the income statement or balance sheet, and write the
statement's figure and the outcome in the last two columns: `ok`, or what differs
and why. The latest value of FY2024 comes from the FY2025 report, which states
FY2024 again as its comparative year.

Rows marked **revised** changed between reports: the FY2025 reports of Carlsberg
and Novo Nordisk state a different FY2024 balance sheet than their FY2024 reports
(Carlsberg total assets 113,328.0 then 113,992.0, Novo Nordisk 465,795.0 then
465,630.0). Check the original against the FY2024 report and the latest against the
FY2025 report.

Known before checking:

- Revenue is net of excise taxes. TotalEnergies and Heineken report it only in an
  extension concept; their ifrs-full revenue is the larger figure before excise
  taxes (ADR 14).
- Novo Nordisk's net income is `ProfitLoss`: it reports no non-controlling
  interests.
- Carlsberg's operating income is null: it presents operating profit before special
  items, which is not mapped. TotalEnergies presents no operating profit.
- KONE, Heineken and TotalEnergies present no total liabilities: it is derived as
  total equity and liabilities minus total equity.

| Company | FY | Metric | Currency | Value (m) | Source | Filing | Statement value | Checked |
|---|---|---|---|---:|---|---|---:|---|
| CARLSBERG A/S | 2024 | revenue | DKK | 75,011.0 | ifrs-full:Revenue | [2025-12-31-ESEF-DK-0](https://filings.xbrl.org/5299001O0WJQYB5GYZ19/2025-12-31/ESEF/DK/0/Carlsberg-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| CARLSBERG A/S | 2024 | operating_income |  | null (not_reported) | — | [2024-12-31-ESEF-DK-0](https://filings.xbrl.org/5299001O0WJQYB5GYZ19/2024-12-31/ESEF/DK/0/Carlsberg-2024-12-31-en/reports/ixbrlviewer.html) |  |  |
| CARLSBERG A/S | 2024 | net_income | DKK | 9,116.0 | ifrs-full:ProfitLossAttributableToOwnersOfParent | [2025-12-31-ESEF-DK-0](https://filings.xbrl.org/5299001O0WJQYB5GYZ19/2025-12-31/ESEF/DK/0/Carlsberg-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| CARLSBERG A/S | 2024 | total_assets **revised** | DKK | 113,992.0 | ifrs-full:Assets | [2025-12-31-ESEF-DK-0](https://filings.xbrl.org/5299001O0WJQYB5GYZ19/2025-12-31/ESEF/DK/0/Carlsberg-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| CARLSBERG A/S | 2024 | total_liabilities **revised** | DKK | 83,380.0 | ifrs-full:Liabilities | [2025-12-31-ESEF-DK-0](https://filings.xbrl.org/5299001O0WJQYB5GYZ19/2025-12-31/ESEF/DK/0/Carlsberg-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| CARLSBERG A/S | 2024 | total_equity | DKK | 30,612.0 | ifrs-full:Equity | [2025-12-31-ESEF-DK-0](https://filings.xbrl.org/5299001O0WJQYB5GYZ19/2025-12-31/ESEF/DK/0/Carlsberg-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| CARLSBERG A/S | 2024 | liabilities_and_equity **revised** | DKK | 113,992.0 | ifrs-full:EquityAndLiabilities | [2025-12-31-ESEF-DK-0](https://filings.xbrl.org/5299001O0WJQYB5GYZ19/2025-12-31/ESEF/DK/0/Carlsberg-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| CARLSBERG A/S | 2024 | cash | DKK | 11,542.0 | ifrs-full:CashAndCashEquivalents | [2025-12-31-ESEF-DK-0](https://filings.xbrl.org/5299001O0WJQYB5GYZ19/2025-12-31/ESEF/DK/0/Carlsberg-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| CARLSBERG A/S | 2025 | revenue | DKK | 89,095.0 | ifrs-full:Revenue | [2025-12-31-ESEF-DK-0](https://filings.xbrl.org/5299001O0WJQYB5GYZ19/2025-12-31/ESEF/DK/0/Carlsberg-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| CARLSBERG A/S | 2025 | operating_income |  | null (not_reported) | — | [2025-12-31-ESEF-DK-0](https://filings.xbrl.org/5299001O0WJQYB5GYZ19/2025-12-31/ESEF/DK/0/Carlsberg-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| CARLSBERG A/S | 2025 | net_income | DKK | 5,955.0 | ifrs-full:ProfitLossAttributableToOwnersOfParent | [2025-12-31-ESEF-DK-0](https://filings.xbrl.org/5299001O0WJQYB5GYZ19/2025-12-31/ESEF/DK/0/Carlsberg-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| CARLSBERG A/S | 2025 | total_assets | DKK | 153,955.0 | ifrs-full:Assets | [2025-12-31-ESEF-DK-0](https://filings.xbrl.org/5299001O0WJQYB5GYZ19/2025-12-31/ESEF/DK/0/Carlsberg-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| CARLSBERG A/S | 2025 | total_liabilities | DKK | 123,279.0 | ifrs-full:Liabilities | [2025-12-31-ESEF-DK-0](https://filings.xbrl.org/5299001O0WJQYB5GYZ19/2025-12-31/ESEF/DK/0/Carlsberg-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| CARLSBERG A/S | 2025 | total_equity | DKK | 30,676.0 | ifrs-full:Equity | [2025-12-31-ESEF-DK-0](https://filings.xbrl.org/5299001O0WJQYB5GYZ19/2025-12-31/ESEF/DK/0/Carlsberg-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| CARLSBERG A/S | 2025 | liabilities_and_equity | DKK | 153,955.0 | ifrs-full:EquityAndLiabilities | [2025-12-31-ESEF-DK-0](https://filings.xbrl.org/5299001O0WJQYB5GYZ19/2025-12-31/ESEF/DK/0/Carlsberg-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| CARLSBERG A/S | 2025 | cash | DKK | 9,585.0 | ifrs-full:CashAndCashEquivalents | [2025-12-31-ESEF-DK-0](https://filings.xbrl.org/5299001O0WJQYB5GYZ19/2025-12-31/ESEF/DK/0/Carlsberg-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| Heineken N.V. | 2024 | revenue | EUR | 29,821.0 | ext:RevenueLessExciseTaxExpense | [2025-12-31-ESEF-NL-0](https://filings.xbrl.org/724500K5PTPSST86UQ23/2025-12-31/ESEF/NL/0/heia-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| Heineken N.V. | 2024 | operating_income | EUR | 3,517.0 | ifrs-full:ProfitLossFromOperatingActivities | [2025-12-31-ESEF-NL-0](https://filings.xbrl.org/724500K5PTPSST86UQ23/2025-12-31/ESEF/NL/0/heia-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| Heineken N.V. | 2024 | net_income | EUR | 978.0 | ifrs-full:ProfitLossAttributableToOwnersOfParent | [2025-12-31-ESEF-NL-0](https://filings.xbrl.org/724500K5PTPSST86UQ23/2025-12-31/ESEF/NL/0/heia-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| Heineken N.V. | 2024 | total_assets | EUR | 53,773.0 | ifrs-full:Assets | [2025-12-31-ESEF-NL-0](https://filings.xbrl.org/724500K5PTPSST86UQ23/2025-12-31/ESEF/NL/0/heia-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| Heineken N.V. | 2024 | total_liabilities | EUR | 31,371.0 | derived: L&E − equity | [2025-12-31-ESEF-NL-0](https://filings.xbrl.org/724500K5PTPSST86UQ23/2025-12-31/ESEF/NL/0/heia-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| Heineken N.V. | 2024 | total_equity | EUR | 22,402.0 | ifrs-full:Equity | [2025-12-31-ESEF-NL-0](https://filings.xbrl.org/724500K5PTPSST86UQ23/2025-12-31/ESEF/NL/0/heia-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| Heineken N.V. | 2024 | liabilities_and_equity | EUR | 53,773.0 | ifrs-full:EquityAndLiabilities | [2025-12-31-ESEF-NL-0](https://filings.xbrl.org/724500K5PTPSST86UQ23/2025-12-31/ESEF/NL/0/heia-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| Heineken N.V. | 2024 | cash | EUR | 2,350.0 | ifrs-full:CashAndCashEquivalents | [2025-12-31-ESEF-NL-0](https://filings.xbrl.org/724500K5PTPSST86UQ23/2025-12-31/ESEF/NL/0/heia-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| Heineken N.V. | 2025 | revenue | EUR | 28,753.0 | ext:RevenueLessExciseTaxExpense | [2025-12-31-ESEF-NL-0](https://filings.xbrl.org/724500K5PTPSST86UQ23/2025-12-31/ESEF/NL/0/heia-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| Heineken N.V. | 2025 | operating_income | EUR | 3,406.0 | ifrs-full:ProfitLossFromOperatingActivities | [2025-12-31-ESEF-NL-0](https://filings.xbrl.org/724500K5PTPSST86UQ23/2025-12-31/ESEF/NL/0/heia-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| Heineken N.V. | 2025 | net_income | EUR | 1,885.0 | ifrs-full:ProfitLossAttributableToOwnersOfParent | [2025-12-31-ESEF-NL-0](https://filings.xbrl.org/724500K5PTPSST86UQ23/2025-12-31/ESEF/NL/0/heia-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| Heineken N.V. | 2025 | total_assets | EUR | 53,753.0 | ifrs-full:Assets | [2025-12-31-ESEF-NL-0](https://filings.xbrl.org/724500K5PTPSST86UQ23/2025-12-31/ESEF/NL/0/heia-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| Heineken N.V. | 2025 | total_liabilities | EUR | 33,139.0 | derived: L&E − equity | [2025-12-31-ESEF-NL-0](https://filings.xbrl.org/724500K5PTPSST86UQ23/2025-12-31/ESEF/NL/0/heia-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| Heineken N.V. | 2025 | total_equity | EUR | 20,614.0 | ifrs-full:Equity | [2025-12-31-ESEF-NL-0](https://filings.xbrl.org/724500K5PTPSST86UQ23/2025-12-31/ESEF/NL/0/heia-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| Heineken N.V. | 2025 | liabilities_and_equity | EUR | 53,753.0 | ifrs-full:EquityAndLiabilities | [2025-12-31-ESEF-NL-0](https://filings.xbrl.org/724500K5PTPSST86UQ23/2025-12-31/ESEF/NL/0/heia-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| Heineken N.V. | 2025 | cash | EUR | 4,773.0 | ifrs-full:CashAndCashEquivalents | [2025-12-31-ESEF-NL-0](https://filings.xbrl.org/724500K5PTPSST86UQ23/2025-12-31/ESEF/NL/0/heia-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| KONE OYJ | 2024 | revenue | EUR | 11,098.4 | ifrs-full:Revenue | [2025-12-31-ESEF-FI-0](https://filings.xbrl.org/2138001CNF45JP5XZK38/2025-12-31/ESEF/FI/0/2138001CNF45JP5XZK38-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| KONE OYJ | 2024 | operating_income | EUR | 1,249.0 | ifrs-full:ProfitLossFromOperatingActivities | [2025-12-31-ESEF-FI-0](https://filings.xbrl.org/2138001CNF45JP5XZK38/2025-12-31/ESEF/FI/0/2138001CNF45JP5XZK38-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| KONE OYJ | 2024 | net_income | EUR | 951.3 | ifrs-full:ProfitLossAttributableToOwnersOfParent | [2025-12-31-ESEF-FI-0](https://filings.xbrl.org/2138001CNF45JP5XZK38/2025-12-31/ESEF/FI/0/2138001CNF45JP5XZK38-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| KONE OYJ | 2024 | total_assets | EUR | 9,284.3 | ifrs-full:Assets | [2025-12-31-ESEF-FI-0](https://filings.xbrl.org/2138001CNF45JP5XZK38/2025-12-31/ESEF/FI/0/2138001CNF45JP5XZK38-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| KONE OYJ | 2024 | total_liabilities | EUR | 6,391.2 | derived: L&E − equity | [2025-12-31-ESEF-FI-0](https://filings.xbrl.org/2138001CNF45JP5XZK38/2025-12-31/ESEF/FI/0/2138001CNF45JP5XZK38-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| KONE OYJ | 2024 | total_equity | EUR | 2,893.1 | ifrs-full:Equity | [2025-12-31-ESEF-FI-0](https://filings.xbrl.org/2138001CNF45JP5XZK38/2025-12-31/ESEF/FI/0/2138001CNF45JP5XZK38-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| KONE OYJ | 2024 | liabilities_and_equity | EUR | 9,284.3 | ifrs-full:EquityAndLiabilities | [2025-12-31-ESEF-FI-0](https://filings.xbrl.org/2138001CNF45JP5XZK38/2025-12-31/ESEF/FI/0/2138001CNF45JP5XZK38-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| KONE OYJ | 2024 | cash | EUR | 576.0 | ifrs-full:CashAndCashEquivalents | [2025-12-31-ESEF-FI-0](https://filings.xbrl.org/2138001CNF45JP5XZK38/2025-12-31/ESEF/FI/0/2138001CNF45JP5XZK38-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| KONE OYJ | 2025 | revenue | EUR | 11,245.2 | ifrs-full:Revenue | [2025-12-31-ESEF-FI-0](https://filings.xbrl.org/2138001CNF45JP5XZK38/2025-12-31/ESEF/FI/0/2138001CNF45JP5XZK38-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| KONE OYJ | 2025 | operating_income | EUR | 1,336.2 | ifrs-full:ProfitLossFromOperatingActivities | [2025-12-31-ESEF-FI-0](https://filings.xbrl.org/2138001CNF45JP5XZK38/2025-12-31/ESEF/FI/0/2138001CNF45JP5XZK38-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| KONE OYJ | 2025 | net_income | EUR | 980.1 | ifrs-full:ProfitLossAttributableToOwnersOfParent | [2025-12-31-ESEF-FI-0](https://filings.xbrl.org/2138001CNF45JP5XZK38/2025-12-31/ESEF/FI/0/2138001CNF45JP5XZK38-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| KONE OYJ | 2025 | total_assets | EUR | 9,052.0 | ifrs-full:Assets | [2025-12-31-ESEF-FI-0](https://filings.xbrl.org/2138001CNF45JP5XZK38/2025-12-31/ESEF/FI/0/2138001CNF45JP5XZK38-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| KONE OYJ | 2025 | total_liabilities | EUR | 6,225.2 | derived: L&E − equity | [2025-12-31-ESEF-FI-0](https://filings.xbrl.org/2138001CNF45JP5XZK38/2025-12-31/ESEF/FI/0/2138001CNF45JP5XZK38-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| KONE OYJ | 2025 | total_equity | EUR | 2,826.8 | ifrs-full:Equity | [2025-12-31-ESEF-FI-0](https://filings.xbrl.org/2138001CNF45JP5XZK38/2025-12-31/ESEF/FI/0/2138001CNF45JP5XZK38-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| KONE OYJ | 2025 | liabilities_and_equity | EUR | 9,052.0 | ifrs-full:EquityAndLiabilities | [2025-12-31-ESEF-FI-0](https://filings.xbrl.org/2138001CNF45JP5XZK38/2025-12-31/ESEF/FI/0/2138001CNF45JP5XZK38-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| KONE OYJ | 2025 | cash | EUR | 440.5 | ifrs-full:CashAndCashEquivalents | [2025-12-31-ESEF-FI-0](https://filings.xbrl.org/2138001CNF45JP5XZK38/2025-12-31/ESEF/FI/0/2138001CNF45JP5XZK38-2025-12-31-en/reports/ixbrlviewer.html) |  |  |
| NOVO NORDISK A/S | 2024 | revenue | DKK | 290,403.0 | ifrs-full:Revenue | [2025-12-31-ESEF-DK-0](https://filings.xbrl.org/549300DAQ1CVT6CXN342/2025-12-31/ESEF/DK/0/NOVO-2025-12-31-1-en/reports/ixbrlviewer.html) |  |  |
| NOVO NORDISK A/S | 2024 | operating_income | DKK | 128,339.0 | ifrs-full:ProfitLossFromOperatingActivities | [2025-12-31-ESEF-DK-0](https://filings.xbrl.org/549300DAQ1CVT6CXN342/2025-12-31/ESEF/DK/0/NOVO-2025-12-31-1-en/reports/ixbrlviewer.html) |  |  |
| NOVO NORDISK A/S | 2024 | net_income | DKK | 100,988.0 | ifrs-full:ProfitLoss | [2025-12-31-ESEF-DK-0](https://filings.xbrl.org/549300DAQ1CVT6CXN342/2025-12-31/ESEF/DK/0/NOVO-2025-12-31-1-en/reports/ixbrlviewer.html) |  |  |
| NOVO NORDISK A/S | 2024 | total_assets **revised** | DKK | 465,630.0 | ifrs-full:Assets | [2025-12-31-ESEF-DK-0](https://filings.xbrl.org/549300DAQ1CVT6CXN342/2025-12-31/ESEF/DK/0/NOVO-2025-12-31-1-en/reports/ixbrlviewer.html) |  |  |
| NOVO NORDISK A/S | 2024 | total_liabilities **revised** | DKK | 322,144.0 | ifrs-full:Liabilities | [2025-12-31-ESEF-DK-0](https://filings.xbrl.org/549300DAQ1CVT6CXN342/2025-12-31/ESEF/DK/0/NOVO-2025-12-31-1-en/reports/ixbrlviewer.html) |  |  |
| NOVO NORDISK A/S | 2024 | total_equity | DKK | 143,486.0 | ifrs-full:Equity | [2025-12-31-ESEF-DK-0](https://filings.xbrl.org/549300DAQ1CVT6CXN342/2025-12-31/ESEF/DK/0/NOVO-2025-12-31-1-en/reports/ixbrlviewer.html) |  |  |
| NOVO NORDISK A/S | 2024 | liabilities_and_equity **revised** | DKK | 465,630.0 | ifrs-full:EquityAndLiabilities | [2025-12-31-ESEF-DK-0](https://filings.xbrl.org/549300DAQ1CVT6CXN342/2025-12-31/ESEF/DK/0/NOVO-2025-12-31-1-en/reports/ixbrlviewer.html) |  |  |
| NOVO NORDISK A/S | 2024 | cash | DKK | 15,655.0 | ifrs-full:CashAndCashEquivalents | [2025-12-31-ESEF-DK-0](https://filings.xbrl.org/549300DAQ1CVT6CXN342/2025-12-31/ESEF/DK/0/NOVO-2025-12-31-1-en/reports/ixbrlviewer.html) |  |  |
| NOVO NORDISK A/S | 2025 | revenue | DKK | 309,064.0 | ifrs-full:Revenue | [2025-12-31-ESEF-DK-0](https://filings.xbrl.org/549300DAQ1CVT6CXN342/2025-12-31/ESEF/DK/0/NOVO-2025-12-31-1-en/reports/ixbrlviewer.html) |  |  |
| NOVO NORDISK A/S | 2025 | operating_income | DKK | 127,658.0 | ifrs-full:ProfitLossFromOperatingActivities | [2025-12-31-ESEF-DK-0](https://filings.xbrl.org/549300DAQ1CVT6CXN342/2025-12-31/ESEF/DK/0/NOVO-2025-12-31-1-en/reports/ixbrlviewer.html) |  |  |
| NOVO NORDISK A/S | 2025 | net_income | DKK | 102,434.0 | ifrs-full:ProfitLoss | [2025-12-31-ESEF-DK-0](https://filings.xbrl.org/549300DAQ1CVT6CXN342/2025-12-31/ESEF/DK/0/NOVO-2025-12-31-1-en/reports/ixbrlviewer.html) |  |  |
| NOVO NORDISK A/S | 2025 | total_assets | DKK | 542,902.0 | ifrs-full:Assets | [2025-12-31-ESEF-DK-0](https://filings.xbrl.org/549300DAQ1CVT6CXN342/2025-12-31/ESEF/DK/0/NOVO-2025-12-31-1-en/reports/ixbrlviewer.html) |  |  |
| NOVO NORDISK A/S | 2025 | total_liabilities | DKK | 348,855.0 | ifrs-full:Liabilities | [2025-12-31-ESEF-DK-0](https://filings.xbrl.org/549300DAQ1CVT6CXN342/2025-12-31/ESEF/DK/0/NOVO-2025-12-31-1-en/reports/ixbrlviewer.html) |  |  |
| NOVO NORDISK A/S | 2025 | total_equity | DKK | 194,047.0 | ifrs-full:Equity | [2025-12-31-ESEF-DK-0](https://filings.xbrl.org/549300DAQ1CVT6CXN342/2025-12-31/ESEF/DK/0/NOVO-2025-12-31-1-en/reports/ixbrlviewer.html) |  |  |
| NOVO NORDISK A/S | 2025 | liabilities_and_equity | DKK | 542,902.0 | ifrs-full:EquityAndLiabilities | [2025-12-31-ESEF-DK-0](https://filings.xbrl.org/549300DAQ1CVT6CXN342/2025-12-31/ESEF/DK/0/NOVO-2025-12-31-1-en/reports/ixbrlviewer.html) |  |  |
| NOVO NORDISK A/S | 2025 | cash | DKK | 26,464.0 | ifrs-full:CashAndCashEquivalents | [2025-12-31-ESEF-DK-0](https://filings.xbrl.org/549300DAQ1CVT6CXN342/2025-12-31/ESEF/DK/0/NOVO-2025-12-31-1-en/reports/ixbrlviewer.html) |  |  |
| TotalEnergies SE | 2024 | revenue | USD | 195,610.0 | ext:RevenueFromContractsWithCustomersExcludingExciseTax | [2025-12-31-ESEF-GB-0](https://filings.xbrl.org/529900S21EQ1BO4ESM68/2025-12-31/ESEF/GB/0/529900S21EQ1BO4ESM68-2025-12-31/reports/ixbrlviewer.html) |  |  |
| TotalEnergies SE | 2024 | operating_income |  | null (not_reported) | — | [2024-12-31-ESEF-GB-0](https://filings.xbrl.org/529900S21EQ1BO4ESM68/2024-12-31/ESEF/GB/0/529900S21EQ1BO4ESM68-2024-12-31/reports/ixbrlviewer.html) |  |  |
| TotalEnergies SE | 2024 | net_income | USD | 15,758.0 | ifrs-full:ProfitLossAttributableToOwnersOfParent | [2025-12-31-ESEF-GB-0](https://filings.xbrl.org/529900S21EQ1BO4ESM68/2025-12-31/ESEF/GB/0/529900S21EQ1BO4ESM68-2025-12-31/reports/ixbrlviewer.html) |  |  |
| TotalEnergies SE | 2024 | total_assets | USD | 285,487.0 | ifrs-full:Assets | [2025-12-31-ESEF-GB-0](https://filings.xbrl.org/529900S21EQ1BO4ESM68/2025-12-31/ESEF/GB/0/529900S21EQ1BO4ESM68-2025-12-31/reports/ixbrlviewer.html) |  |  |
| TotalEnergies SE | 2024 | total_liabilities | USD | 165,232.0 | derived: L&E − equity | [2025-12-31-ESEF-GB-0](https://filings.xbrl.org/529900S21EQ1BO4ESM68/2025-12-31/ESEF/GB/0/529900S21EQ1BO4ESM68-2025-12-31/reports/ixbrlviewer.html) |  |  |
| TotalEnergies SE | 2024 | total_equity | USD | 120,255.0 | ifrs-full:Equity | [2025-12-31-ESEF-GB-0](https://filings.xbrl.org/529900S21EQ1BO4ESM68/2025-12-31/ESEF/GB/0/529900S21EQ1BO4ESM68-2025-12-31/reports/ixbrlviewer.html) |  |  |
| TotalEnergies SE | 2024 | liabilities_and_equity | USD | 285,487.0 | ifrs-full:EquityAndLiabilities | [2025-12-31-ESEF-GB-0](https://filings.xbrl.org/529900S21EQ1BO4ESM68/2025-12-31/ESEF/GB/0/529900S21EQ1BO4ESM68-2025-12-31/reports/ixbrlviewer.html) |  |  |
| TotalEnergies SE | 2024 | cash | USD | 25,844.0 | ifrs-full:CashAndCashEquivalents | [2025-12-31-ESEF-GB-0](https://filings.xbrl.org/529900S21EQ1BO4ESM68/2025-12-31/ESEF/GB/0/529900S21EQ1BO4ESM68-2025-12-31/reports/ixbrlviewer.html) |  |  |
| TotalEnergies SE | 2025 | revenue | USD | 182,344.0 | ext:RevenueFromContractsWithCustomersExcludingExciseTax | [2025-12-31-ESEF-GB-0](https://filings.xbrl.org/529900S21EQ1BO4ESM68/2025-12-31/ESEF/GB/0/529900S21EQ1BO4ESM68-2025-12-31/reports/ixbrlviewer.html) |  |  |
| TotalEnergies SE | 2025 | operating_income |  | null (not_reported) | — | [2025-12-31-ESEF-GB-0](https://filings.xbrl.org/529900S21EQ1BO4ESM68/2025-12-31/ESEF/GB/0/529900S21EQ1BO4ESM68-2025-12-31/reports/ixbrlviewer.html) |  |  |
| TotalEnergies SE | 2025 | net_income | USD | 13,127.0 | ifrs-full:ProfitLossAttributableToOwnersOfParent | [2025-12-31-ESEF-GB-0](https://filings.xbrl.org/529900S21EQ1BO4ESM68/2025-12-31/ESEF/GB/0/529900S21EQ1BO4ESM68-2025-12-31/reports/ixbrlviewer.html) |  |  |
| TotalEnergies SE | 2025 | total_assets | USD | 291,055.0 | ifrs-full:Assets | [2025-12-31-ESEF-GB-0](https://filings.xbrl.org/529900S21EQ1BO4ESM68/2025-12-31/ESEF/GB/0/529900S21EQ1BO4ESM68-2025-12-31/reports/ixbrlviewer.html) |  |  |
| TotalEnergies SE | 2025 | total_liabilities | USD | 173,532.0 | derived: L&E − equity | [2025-12-31-ESEF-GB-0](https://filings.xbrl.org/529900S21EQ1BO4ESM68/2025-12-31/ESEF/GB/0/529900S21EQ1BO4ESM68-2025-12-31/reports/ixbrlviewer.html) |  |  |
| TotalEnergies SE | 2025 | total_equity | USD | 117,523.0 | ifrs-full:Equity | [2025-12-31-ESEF-GB-0](https://filings.xbrl.org/529900S21EQ1BO4ESM68/2025-12-31/ESEF/GB/0/529900S21EQ1BO4ESM68-2025-12-31/reports/ixbrlviewer.html) |  |  |
| TotalEnergies SE | 2025 | liabilities_and_equity | USD | 291,055.0 | ifrs-full:EquityAndLiabilities | [2025-12-31-ESEF-GB-0](https://filings.xbrl.org/529900S21EQ1BO4ESM68/2025-12-31/ESEF/GB/0/529900S21EQ1BO4ESM68-2025-12-31/reports/ixbrlviewer.html) |  |  |
| TotalEnergies SE | 2025 | cash | USD | 26,202.0 | ifrs-full:CashAndCashEquivalents | [2025-12-31-ESEF-GB-0](https://filings.xbrl.org/529900S21EQ1BO4ESM68/2025-12-31/ESEF/GB/0/529900S21EQ1BO4ESM68-2025-12-31/reports/ixbrlviewer.html) |  |  |

## First run on Databricks (2026-12-16, dev, mapping v4, pipeline v1)

The downloader kept 24 reports (FY2020-2025, as filings.xbrl.org has them with an
xBRL-JSON) and skipped 9 copies in other languages; none failed. One job run loaded
7 index files and 24 reports into Bronze (7 checks, no failures), 24 filings, 5
entities and 9,237 facts into Silver, and 457 metric values (32 of them derived
liabilities) and 8 `not_reported` nulls. Gold built with the same two warnings as before the EU slice
(`accounting_equation` 1, `mapped_concept_changed` 6, all US). The coverage report
has 24 EU company-years, none missing and no concept changes; the only nulls are
Carlsberg's and TotalEnergies' operating income.

Not on filings.xbrl.org with an xBRL-JSON: Carlsberg and TotalEnergies before
FY2022, KONE and Heineken before FY2021.
