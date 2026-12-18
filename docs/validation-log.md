# Validation log: US slice

Phase 1 step 16: every value of the US slice, checked by hand against the
published statements. The rows were generated from `gold.fct_financials` on dev
(2026-12-15, mapping v1, pipeline v1), for each company's two most recent fiscal
years with a 10-K. Values are in USD millions, rounded to one decimal.

How to check a row: open the filing link, then the primary document, and find the
line on the income statement or balance sheet (cash: the balance sheet line, not
the cash flow total). Write the statement's figure and the outcome in the last two
columns: `ok`, or what differs and why.

Rows marked **revised** show the latest value; check the original against the
filing of that year and the latest against the later filing. Derived liabilities
should equal the statement's total liabilities and equity minus total equity.

Known before checking:

- Exxon's revenue is its "Sales and other operating revenue" line (mapping v3,
  ADR 8 and ADR 12). The two Exxon revenue rows were regenerated on 2026-12-16;
  under mapping v1 they held `Revenues`, which Exxon uses for "Total revenues and
  other income" (349,585.0 and 332,238.0).
- Exxon reports no operating income subtotal, so it is null by design.
- Apple and GoPro report no equity including non-controlling interests; their
  `total_equity` is equity attributable to the parent, which is exact only without
  such interests.

| Company | FY | Metric | Value (USD m) | Source | Filing | Statement value | Checked |
|---|---|---|---:|---|---|---:|---|
| Apple Inc. | 2025 | revenue | 416,161.0 | RevenueFromContractWithCustomerExcludingAssessedTax | [10-K 0000320193-26-000026](https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/0000320193-26-000026-index.htm) |  |  |
| Apple Inc. | 2025 | operating_income | 133,050.0 | OperatingIncomeLoss | [10-K 0000320193-26-000026](https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/0000320193-26-000026-index.htm) |  |  |
| Apple Inc. | 2025 | net_income | 112,010.0 | NetIncomeLoss | [10-K 0000320193-26-000026](https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/0000320193-26-000026-index.htm) |  |  |
| Apple Inc. | 2025 | total_assets | 359,241.0 | Assets | [10-K 0000320193-26-000026](https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/0000320193-26-000026-index.htm) |  |  |
| Apple Inc. | 2025 | total_liabilities | 285,508.0 | Liabilities | [10-K 0000320193-26-000026](https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/0000320193-26-000026-index.htm) |  |  |
| Apple Inc. | 2025 | total_equity | 73,733.0 | StockholdersEquity | [10-K 0000320193-26-000026](https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/0000320193-26-000026-index.htm) |  |  |
| Apple Inc. | 2025 | liabilities_and_equity | 359,241.0 | LiabilitiesAndStockholdersEquity | [10-K 0000320193-26-000026](https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/0000320193-26-000026-index.htm) |  |  |
| Apple Inc. | 2025 | cash | 35,934.0 | CashAndCashEquivalentsAtCarryingValue | [10-K 0000320193-26-000026](https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/0000320193-26-000026-index.htm) |  |  |
| Apple Inc. | 2026 | revenue | 478,834.0 | RevenueFromContractWithCustomerExcludingAssessedTax | [10-K 0000320193-26-000026](https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/0000320193-26-000026-index.htm) |  |  |
| Apple Inc. | 2026 | operating_income | 158,063.0 | OperatingIncomeLoss | [10-K 0000320193-26-000026](https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/0000320193-26-000026-index.htm) |  |  |
| Apple Inc. | 2026 | net_income | 132,175.0 | NetIncomeLoss | [10-K 0000320193-26-000026](https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/0000320193-26-000026-index.htm) |  |  |
| Apple Inc. | 2026 | total_assets | 404,548.0 | Assets | [10-K 0000320193-26-000026](https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/0000320193-26-000026-index.htm) |  |  |
| Apple Inc. | 2026 | total_liabilities | 292,455.0 | Liabilities | [10-K 0000320193-26-000026](https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/0000320193-26-000026-index.htm) |  |  |
| Apple Inc. | 2026 | total_equity | 112,093.0 | StockholdersEquity | [10-K 0000320193-26-000026](https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/0000320193-26-000026-index.htm) |  |  |
| Apple Inc. | 2026 | liabilities_and_equity | 404,548.0 | LiabilitiesAndStockholdersEquity | [10-K 0000320193-26-000026](https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/0000320193-26-000026-index.htm) |  |  |
| Apple Inc. | 2026 | cash | 36,305.0 | CashAndCashEquivalentsAtCarryingValue | [10-K 0000320193-26-000026](https://www.sec.gov/Archives/edgar/data/320193/000032019326000026/0000320193-26-000026-index.htm) |  |  |
| EXXON MOBIL CORP | 2024 | revenue | 339,247.0 | Revenues [ProductOrService=SalesAndOtherOperatingRevenue] | [10-K 0000034088-26-000045](https://www.sec.gov/Archives/edgar/data/34088/000003408826000045/0000034088-26-000045-index.htm) |  |  |
| EXXON MOBIL CORP | 2024 | operating_income |  | null: not_reported | [10-K 0000034088-25-000010](https://www.sec.gov/Archives/edgar/data/34088/000003408825000010/0000034088-25-000010-index.htm) |  |  |
| EXXON MOBIL CORP | 2024 | net_income | 33,680.0 | NetIncomeLoss | [10-K 0000034088-26-000045](https://www.sec.gov/Archives/edgar/data/34088/000003408826000045/0000034088-26-000045-index.htm) |  |  |
| EXXON MOBIL CORP | 2024 | total_assets | 453,475.0 | Assets | [10-K 0000034088-26-000045](https://www.sec.gov/Archives/edgar/data/34088/000003408826000045/0000034088-26-000045-index.htm) |  |  |
| EXXON MOBIL CORP | 2024 | total_liabilities | 182,869.0 | Liabilities | [10-K 0000034088-26-000045](https://www.sec.gov/Archives/edgar/data/34088/000003408826000045/0000034088-26-000045-index.htm) |  |  |
| EXXON MOBIL CORP | 2024 | total_equity | 270,606.0 | StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest | [10-K 0000034088-26-000045](https://www.sec.gov/Archives/edgar/data/34088/000003408826000045/0000034088-26-000045-index.htm) |  |  |
| EXXON MOBIL CORP | 2024 | liabilities_and_equity | 453,475.0 | LiabilitiesAndStockholdersEquity | [10-K 0000034088-26-000045](https://www.sec.gov/Archives/edgar/data/34088/000003408826000045/0000034088-26-000045-index.htm) |  |  |
| EXXON MOBIL CORP | 2024 | cash | 23,029.0 | CashAndCashEquivalentsAtCarryingValue | [10-K 0000034088-26-000045](https://www.sec.gov/Archives/edgar/data/34088/000003408826000045/0000034088-26-000045-index.htm) |  |  |
| EXXON MOBIL CORP | 2025 | revenue | 323,905.0 | Revenues [ProductOrService=SalesAndOtherOperatingRevenue] | [10-K 0000034088-26-000045](https://www.sec.gov/Archives/edgar/data/34088/000003408826000045/0000034088-26-000045-index.htm) |  |  |
| EXXON MOBIL CORP | 2025 | operating_income |  | null: not_reported | [10-K 0000034088-26-000045](https://www.sec.gov/Archives/edgar/data/34088/000003408826000045/0000034088-26-000045-index.htm) |  |  |
| EXXON MOBIL CORP | 2025 | net_income | 28,844.0 | NetIncomeLoss | [10-K 0000034088-26-000045](https://www.sec.gov/Archives/edgar/data/34088/000003408826000045/0000034088-26-000045-index.htm) |  |  |
| EXXON MOBIL CORP | 2025 | total_assets | 448,980.0 | Assets | [10-K 0000034088-26-000045](https://www.sec.gov/Archives/edgar/data/34088/000003408826000045/0000034088-26-000045-index.htm) |  |  |
| EXXON MOBIL CORP | 2025 | total_liabilities | 182,354.0 | Liabilities | [10-K 0000034088-26-000045](https://www.sec.gov/Archives/edgar/data/34088/000003408826000045/0000034088-26-000045-index.htm) |  |  |
| EXXON MOBIL CORP | 2025 | total_equity | 266,626.0 | StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest | [10-K 0000034088-26-000045](https://www.sec.gov/Archives/edgar/data/34088/000003408826000045/0000034088-26-000045-index.htm) |  |  |
| EXXON MOBIL CORP | 2025 | liabilities_and_equity | 448,980.0 | LiabilitiesAndStockholdersEquity | [10-K 0000034088-26-000045](https://www.sec.gov/Archives/edgar/data/34088/000003408826000045/0000034088-26-000045-index.htm) |  |  |
| EXXON MOBIL CORP | 2025 | cash | 10,681.0 | CashAndCashEquivalentsAtCarryingValue | [10-K 0000034088-26-000045](https://www.sec.gov/Archives/edgar/data/34088/000003408826000045/0000034088-26-000045-index.htm) |  |  |
| GoPro, Inc. | 2024 | revenue | 801.5 | Revenues | [10-K/A 0001500435-26-000068](https://www.sec.gov/Archives/edgar/data/1500435/000150043526000068/0001500435-26-000068-index.htm) |  |  |
| GoPro, Inc. | 2024 | operating_income | -135.0 | OperatingIncomeLoss | [10-K/A 0001500435-26-000068](https://www.sec.gov/Archives/edgar/data/1500435/000150043526000068/0001500435-26-000068-index.htm) |  |  |
| GoPro, Inc. | 2024 | net_income | -432.3 | NetIncomeLoss | [10-K/A 0001500435-26-000068](https://www.sec.gov/Archives/edgar/data/1500435/000150043526000068/0001500435-26-000068-index.htm) |  |  |
| GoPro, Inc. | 2024 | total_assets | 543.7 | Assets | [10-K/A 0001500435-26-000068](https://www.sec.gov/Archives/edgar/data/1500435/000150043526000068/0001500435-26-000068-index.htm) |  |  |
| GoPro, Inc. | 2024 | total_liabilities | 392.0 | Liabilities | [10-K/A 0001500435-26-000068](https://www.sec.gov/Archives/edgar/data/1500435/000150043526000068/0001500435-26-000068-index.htm) |  |  |
| GoPro, Inc. | 2024 | total_equity | 151.7 | StockholdersEquity | [10-K/A 0001500435-26-000068](https://www.sec.gov/Archives/edgar/data/1500435/000150043526000068/0001500435-26-000068-index.htm) |  |  |
| GoPro, Inc. | 2024 | liabilities_and_equity | 543.7 | LiabilitiesAndStockholdersEquity | [10-K/A 0001500435-26-000068](https://www.sec.gov/Archives/edgar/data/1500435/000150043526000068/0001500435-26-000068-index.htm) |  |  |
| GoPro, Inc. | 2024 | cash | 102.8 | CashAndCashEquivalentsAtCarryingValue | [10-K/A 0001500435-26-000068](https://www.sec.gov/Archives/edgar/data/1500435/000150043526000068/0001500435-26-000068-index.htm) |  |  |
| GoPro, Inc. | 2025 | revenue | 651.5 | Revenues | [10-K/A 0001500435-26-000068](https://www.sec.gov/Archives/edgar/data/1500435/000150043526000068/0001500435-26-000068-index.htm) |  |  |
| GoPro, Inc. | 2025 | operating_income | -83.3 | OperatingIncomeLoss | [10-K/A 0001500435-26-000068](https://www.sec.gov/Archives/edgar/data/1500435/000150043526000068/0001500435-26-000068-index.htm) |  |  |
| GoPro, Inc. | 2025 | net_income | -92.6 | NetIncomeLoss (revised; originally -93.5) | [10-K/A 0001500435-26-000068](https://www.sec.gov/Archives/edgar/data/1500435/000150043526000068/0001500435-26-000068-index.htm) |  |  |
| GoPro, Inc. | 2025 | total_assets | 428.0 | Assets | [10-K/A 0001500435-26-000068](https://www.sec.gov/Archives/edgar/data/1500435/000150043526000068/0001500435-26-000068-index.htm) |  |  |
| GoPro, Inc. | 2025 | total_liabilities | 350.6 | Liabilities (revised; originally 351.4) | [10-K/A 0001500435-26-000068](https://www.sec.gov/Archives/edgar/data/1500435/000150043526000068/0001500435-26-000068-index.htm) |  |  |
| GoPro, Inc. | 2025 | total_equity | 77.4 | StockholdersEquity (revised; originally 76.5) | [10-K/A 0001500435-26-000068](https://www.sec.gov/Archives/edgar/data/1500435/000150043526000068/0001500435-26-000068-index.htm) |  |  |
| GoPro, Inc. | 2025 | liabilities_and_equity | 428.0 | LiabilitiesAndStockholdersEquity | [10-K/A 0001500435-26-000068](https://www.sec.gov/Archives/edgar/data/1500435/000150043526000068/0001500435-26-000068-index.htm) |  |  |
| GoPro, Inc. | 2025 | cash | 49.7 | CashAndCashEquivalentsAtCarryingValue | [10-K/A 0001500435-26-000068](https://www.sec.gov/Archives/edgar/data/1500435/000150043526000068/0001500435-26-000068-index.htm) |  |  |
| HONEYWELL INTERNATIONAL INC | 2024 | revenue | 34,717.0 | RevenueFromContractWithCustomerExcludingAssessedTax (revised; originally 38,498.0) | [10-K 0000773840-26-000013](https://www.sec.gov/Archives/edgar/data/773840/000077384026000013/0000773840-26-000013-index.htm) |  |  |
| HONEYWELL INTERNATIONAL INC | 2024 | operating_income | 7,667.0 | OperatingIncomeLoss (revised; originally 8,699.0) | [10-K 0000773840-26-000013](https://www.sec.gov/Archives/edgar/data/773840/000077384026000013/0000773840-26-000013-index.htm) |  |  |
| HONEYWELL INTERNATIONAL INC | 2024 | net_income | 5,705.0 | NetIncomeLoss | [10-K 0000773840-26-000013](https://www.sec.gov/Archives/edgar/data/773840/000077384026000013/0000773840-26-000013-index.htm) |  |  |
| HONEYWELL INTERNATIONAL INC | 2024 | total_assets | 75,196.0 | Assets | [10-K 0000773840-26-000013](https://www.sec.gov/Archives/edgar/data/773840/000077384026000013/0000773840-26-000013-index.htm) |  |  |
| HONEYWELL INTERNATIONAL INC | 2024 | total_liabilities | 56,042.0 | derived: L&E − equity | [10-K 0000773840-26-000013](https://www.sec.gov/Archives/edgar/data/773840/000077384026000013/0000773840-26-000013-index.htm) |  |  |
| HONEYWELL INTERNATIONAL INC | 2024 | total_equity | 19,154.0 | StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest | [10-K 0000773840-26-000013](https://www.sec.gov/Archives/edgar/data/773840/000077384026000013/0000773840-26-000013-index.htm) |  |  |
| HONEYWELL INTERNATIONAL INC | 2024 | liabilities_and_equity | 75,196.0 | LiabilitiesAndStockholdersEquity | [10-K 0000773840-26-000013](https://www.sec.gov/Archives/edgar/data/773840/000077384026000013/0000773840-26-000013-index.htm) |  |  |
| HONEYWELL INTERNATIONAL INC | 2024 | cash | 9,906.0 | CashAndCashEquivalentsAtCarryingValue (revised; originally 10,567.0) | [10-K 0000773840-26-000013](https://www.sec.gov/Archives/edgar/data/773840/000077384026000013/0000773840-26-000013-index.htm) |  |  |
| HONEYWELL INTERNATIONAL INC | 2025 | revenue | 37,442.0 | RevenueFromContractWithCustomerExcludingAssessedTax | [10-K 0000773840-26-000013](https://www.sec.gov/Archives/edgar/data/773840/000077384026000013/0000773840-26-000013-index.htm) |  |  |
| HONEYWELL INTERNATIONAL INC | 2025 | operating_income | 8,127.0 | OperatingIncomeLoss | [10-K 0000773840-26-000013](https://www.sec.gov/Archives/edgar/data/773840/000077384026000013/0000773840-26-000013-index.htm) |  |  |
| HONEYWELL INTERNATIONAL INC | 2025 | net_income | 4,729.0 | NetIncomeLoss | [10-K 0000773840-26-000013](https://www.sec.gov/Archives/edgar/data/773840/000077384026000013/0000773840-26-000013-index.htm) |  |  |
| HONEYWELL INTERNATIONAL INC | 2025 | total_assets | 73,681.0 | Assets | [10-K 0000773840-26-000013](https://www.sec.gov/Archives/edgar/data/773840/000077384026000013/0000773840-26-000013-index.htm) |  |  |
| HONEYWELL INTERNATIONAL INC | 2025 | total_liabilities | 58,651.0 | derived: L&E − equity | [10-K 0000773840-26-000013](https://www.sec.gov/Archives/edgar/data/773840/000077384026000013/0000773840-26-000013-index.htm) |  |  |
| HONEYWELL INTERNATIONAL INC | 2025 | total_equity | 15,030.0 | StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest | [10-K 0000773840-26-000013](https://www.sec.gov/Archives/edgar/data/773840/000077384026000013/0000773840-26-000013-index.htm) |  |  |
| HONEYWELL INTERNATIONAL INC | 2025 | liabilities_and_equity | 73,681.0 | LiabilitiesAndStockholdersEquity | [10-K 0000773840-26-000013](https://www.sec.gov/Archives/edgar/data/773840/000077384026000013/0000773840-26-000013-index.htm) |  |  |
| HONEYWELL INTERNATIONAL INC | 2025 | cash | 12,487.0 | CashAndCashEquivalentsAtCarryingValue | [10-K 0000773840-26-000013](https://www.sec.gov/Archives/edgar/data/773840/000077384026000013/0000773840-26-000013-index.htm) |  |  |
| Walmart Inc. | 2025 | revenue | 680,985.0 | Revenues | [10-K 0000104169-26-000055](https://www.sec.gov/Archives/edgar/data/104169/000010416926000055/0000104169-26-000055-index.htm) |  |  |
| Walmart Inc. | 2025 | operating_income | 29,348.0 | OperatingIncomeLoss | [10-K 0000104169-26-000055](https://www.sec.gov/Archives/edgar/data/104169/000010416926000055/0000104169-26-000055-index.htm) |  |  |
| Walmart Inc. | 2025 | net_income | 19,436.0 | NetIncomeLoss | [10-K 0000104169-26-000055](https://www.sec.gov/Archives/edgar/data/104169/000010416926000055/0000104169-26-000055-index.htm) |  |  |
| Walmart Inc. | 2025 | total_assets | 260,823.0 | Assets | [10-K 0000104169-26-000055](https://www.sec.gov/Archives/edgar/data/104169/000010416926000055/0000104169-26-000055-index.htm) |  |  |
| Walmart Inc. | 2025 | total_liabilities | 163,402.0 | derived: L&E − equity | [10-K 0000104169-26-000055](https://www.sec.gov/Archives/edgar/data/104169/000010416926000055/0000104169-26-000055-index.htm) |  |  |
| Walmart Inc. | 2025 | total_equity | 97,421.0 | StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest | [10-K 0000104169-26-000055](https://www.sec.gov/Archives/edgar/data/104169/000010416926000055/0000104169-26-000055-index.htm) |  |  |
| Walmart Inc. | 2025 | liabilities_and_equity | 260,823.0 | LiabilitiesAndStockholdersEquity | [10-K 0000104169-26-000055](https://www.sec.gov/Archives/edgar/data/104169/000010416926000055/0000104169-26-000055-index.htm) |  |  |
| Walmart Inc. | 2025 | cash | 9,037.0 | CashAndCashEquivalentsAtCarryingValue | [10-K 0000104169-26-000055](https://www.sec.gov/Archives/edgar/data/104169/000010416926000055/0000104169-26-000055-index.htm) |  |  |
| Walmart Inc. | 2026 | revenue | 713,163.0 | Revenues | [10-K 0000104169-26-000055](https://www.sec.gov/Archives/edgar/data/104169/000010416926000055/0000104169-26-000055-index.htm) |  |  |
| Walmart Inc. | 2026 | operating_income | 29,825.0 | OperatingIncomeLoss | [10-K 0000104169-26-000055](https://www.sec.gov/Archives/edgar/data/104169/000010416926000055/0000104169-26-000055-index.htm) |  |  |
| Walmart Inc. | 2026 | net_income | 21,893.0 | NetIncomeLoss | [10-K 0000104169-26-000055](https://www.sec.gov/Archives/edgar/data/104169/000010416926000055/0000104169-26-000055-index.htm) |  |  |
| Walmart Inc. | 2026 | total_assets | 284,668.0 | Assets | [10-K 0000104169-26-000055](https://www.sec.gov/Archives/edgar/data/104169/000010416926000055/0000104169-26-000055-index.htm) |  |  |
| Walmart Inc. | 2026 | total_liabilities | 178,781.0 | derived: L&E − equity | [10-K 0000104169-26-000055](https://www.sec.gov/Archives/edgar/data/104169/000010416926000055/0000104169-26-000055-index.htm) |  |  |
| Walmart Inc. | 2026 | total_equity | 105,887.0 | StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest | [10-K 0000104169-26-000055](https://www.sec.gov/Archives/edgar/data/104169/000010416926000055/0000104169-26-000055-index.htm) |  |  |
| Walmart Inc. | 2026 | liabilities_and_equity | 284,668.0 | LiabilitiesAndStockholdersEquity | [10-K 0000104169-26-000055](https://www.sec.gov/Archives/edgar/data/104169/000010416926000055/0000104169-26-000055-index.htm) |  |  |
| Walmart Inc. | 2026 | cash | 10,727.0 | CashAndCashEquivalentsAtCarryingValue | [10-K 0000104169-26-000055](https://www.sec.gov/Archives/edgar/data/104169/000010416926000055/0000104169-26-000055-index.htm) |  |  |

## Gate results on Databricks (2026-12-16, dev, mapping v3, pipeline v1)

Checksums: per Silver and Gold table, the row count and the sum of `xxhash64` over
each row's JSON, all columns except `updated_at` (the merge time).

**Criterion 3, two runs on the same input.** A second job run right after the first
(run 929297295457747)
loaded nothing new (0 Bronze rows, 0 Silver rows inserted or updated) and left all 13
Silver and Gold tables with the same row counts and checksums. Pass.

**Criterion 7, full rebuild from Bronze.** Silver (tables and stream checkpoints) and
Gold were dropped, Bronze and the landed files kept, and the job run once
(run 962899489986809):
about 5 minutes end to end (09:14:48 to 09:19:47 UTC, from the `bundle run` call to
its return), for 129,466 facts, 18,031 filings, 5 entities and 1,795 metric values.
Gold came out identical to the incremental build, as did `silver.facts`,
`silver.metric_values` and `silver.facts_quarantine`. `silver.filings` and
`silver.entities` matched in every data column; only provenance differs, as ADR 6
explains. `silver.metric_mapping` holds only v3 afterwards: the rows of earlier versions
went with the table. Pass.

**Mapping v1 to v3 Gold diff.** Of 1,795 history rows, only Exxon revenue changed
(45 rows): FY2017-2021 from the total including other income to the sales line
(e.g. 2019: 264,938 to 255,583), FY2022-2025 to the sales line from its
`ProductOrService` member (e.g. 2024: 349,585 to 339,247); FY2009-2016 keep their
values under Exxon's own mapping row. `mapped_concept_changed` warns on two more
years, both real: Exxon 2019 and 2022.

**Mapping v3 to v4 Gold diff (EU slice added, 2026-12-16).** `silver.metric_values`
before and after the v4 run (Delta versions 1 and 2), US entities only, every
column but `mapping_version` and provenance: 1,795 rows on each side, none
differs. The IFRS rows changed no US value.

## Gate results with all 10 companies (2026-12-16, dev, mapping v4, pipeline v1)

**Criterion 3, two runs on the same input.** `make idempotency`: a snapshot of every
Silver and Gold table, a job run
(run 435736284835153),
another snapshot. All 15 tables (with `silver.exchange_rates` and
`gold.mart_company_comparison`) kept the same row counts and checksums. Pass.

**Criterion 6, lineage.** Every query of `notebooks/lineage_walkthrough.sql` ran on
the dev SQL warehouse with its parameter markers, for GoPro net income 2025 (two
versions, the 10-K/A revision), Exxon revenue 2024 (a data sets fact, ADR 12),
Novo Nordisk revenue 2025 (an ESEF report) and Walmart total liabilities FY2026
(derived): each reached its mapping row, its fact, its landed file with the
manifest's hash and source URL, and its filing URL. Pass. The notebook's widgets
themselves are still to be run once in the UI.

**Criterion 7, full rebuild from Bronze.** Silver and Gold tables and the Silver
checkpoints dropped, Bronze and the landed files kept, one job run
(run 1107756918982606):
6 minutes 10 seconds end to end (14:07:12 to 14:13:22 UTC), for 138,703 facts,
18,055 filings, 10 entities, 2,260 metric values and 264,498 exchange rates. Every
Gold table, and 5 of the 7 Silver ones, came out identical to the incremental
build. `silver.filings` has the same rows with other provenance (ADR 6), and
`silver.metric_mapping` holds only the 27 v4 rows (the 15 v3 rows went with the
table). Pass.

## Quality warnings explained (criterion 5, dev run of 2026-12-16)

Every warning of the latest run, all 10 companies. `balance_sheet_total` passes
for every company-year.

- **`accounting_equation`, 1: GoPro at 2013-12-31** (10-K 0001500435-15-000007).
  Total assets 439.671M, total liabilities 367.839M, equity -5.366M: 77.198M
  apart. The same filing reports exactly 77.198M as
  `TemporaryEquityCarryingAmountAttributableToParent`: GoPro's convertible
  preferred stock before its 2014 IPO, presented between liabilities and equity
  (temporary equity). Neither metric includes it, so the equation cannot hold.
  Correct as reported; no change.
- **`implausible_period`, 1 quarantined fact: Walmart cash at 2012-12-31** in its
  FY2012 10-K (0001193125-12-134679), filed 2012-03-27. A balance cannot be dated
  after the filing that reports it. The same filing reports the balance sheet's
  cash at 2012-01-31 (6,550M), which is the value Gold has. The stray fact
  (6,600M) stays in `silver.facts_quarantine`.
- **`mapped_concept_changed`, 6: revenue concepts that changed with the
  taxonomy.** Apple 2018 (`SalesRevenueNet` to `Revenues`) and 2019 (to
  `RevenueFromContractWithCustomerExcludingAssessedTax`, ASC 606); Honeywell 2012
  (`Revenues` to `SalesRevenueNet`) and 2018 (ASC 606); Exxon 2019 and 2022
  (explained under the mapping v1 to v3 diff above). Each is the same statement
  line under a new concept; the ASC 606 years also changed how revenue is
  recognised, which the companies disclose. Real, and kept as warnings.
- **`metric_not_reported`, 43 of 840: nulls with a stated reason.**
  - Exxon operating income, FY2009-2025 (17): no operating income subtotal.
  - Honeywell operating income, FY2009-2023 (15): no operating income line on
    its income statement (ADR 12).
  - Carlsberg operating income, FY2022-2025 (4): it presents operating profit
    before special items, which is not mapped.
  - TotalEnergies operating income, FY2022-2025 (4): no operating profit line.
  - Exxon revenue FY2009-2010 (2) and Honeywell total assets FY2010 (1): not in
    that year's own 10-K, filled by a later one (`filled_later` in the coverage
    report).

## First run with the full universe (2026-12-17, dev, mapping v4, pipeline v1)

The 50 companies of `config/universe.toml` (30 US, 20 EU), downloaded with
`make ingest` and processed by one job run (56840622545700), incrementally on top
of the 10-company data.

**Downloads.** No failures.

| Source | Files | Size |
|---|---|---|
| EDGAR submissions | 25 new, 5 unchanged | 9 MB |
| EDGAR submissions history | 115 new (25 companies), 8 unchanged | 35 MB |
| EDGAR Company Facts | 25 new, 5 unchanged | 123 MB |
| ESEF reports | 83 new (15 companies), 24 unchanged; 54 non-English copies skipped | 466 MB kept, 349 MB skipped |
| ESEF index files, ECB rates | unchanged, and the 2026 rates file | 36 MB |

**Job run.** 7.8 minutes, every task passed.

| Task | Minutes |
|---|---|
| bronze | 2.4 |
| silver_submissions, silver_facts, silver_ecb (parallel) | 1.1 |
| silver_fsds | 0.5 |
| silver_esef | 0.9 |
| silver_metrics | 0.9 |
| gold (dbt build) | 2.1 |

**Row counts.**

| Table | Rows |
|---|---|
| bronze.edgar_companyfacts | 30 |
| bronze.esef_xbrl_json | 107 |
| bronze.edgar_fsds | 13,411 |
| silver.filings | 273,257 |
| silver.entities | 50 |
| silver.facts | 907,363 |
| silver.facts_quarantine | 1 |
| silver.metric_values | 12,392 |
| silver.exchange_rates | 264,527 |
| gold.fct_financials_history | 12,392 |
| gold.fct_financials | 5,293 |
| gold.mart_company_comparison | 5,293 |

**Coverage, FY2019-FY2025** (`rpt_mapping_coverage`). No metric is missing for
any company-year: every gap is an explicit null with a reason. 30 companies have
every metric for every year. EU companies start at FY2020 or FY2021, when their
ESEF reports do; TotalEnergies and Carlsberg at FY2022, as in the slice.

Nulls by company and metric, FY2019-FY2025:

- Expected, no such subtotal: operating income of Johnson & Johnson, Pfizer,
  Nike, Chevron and JPMorgan (7 years each), Exxon, Honeywell FY2019-2021, and 30
  EU company-years (Airbus, ING, EDP, TotalEnergies, Carlsberg).
- To review (Phase 3 step 7): Caterpillar net income (all 7 years); cash of
  Target (7), Procter & Gamble (FY2020-2025), JPMorgan (7) and Chevron (3);
  Target net income FY2019; 13 EU net income nulls (companies that tag only
  ProfitLoss).

**Quality warnings.**

| Rule | Failed | Notes |
|---|---|---|
| fiscal_year_label_matches_edgar | 0 | Target and Home Depot named by start, as their latest 10-K states |
| accounting_equation | 92 | See below |
| mapped_concept_changed | 47 | Not yet reviewed |
| equity_excludes_noncontrolling_interests | 1 | Not yet reviewed |
| metric_not_reported (Silver) | 273 of 4,752 | The nulls above, over every year |
| implausible_period (Silver, quarantine) | 1 | Walmart, as before |

`accounting_equation` by company: UnitedHealth 27 and Tesla 23 (both carry
redeemable non-controlling interests between liabilities and equity, as GoPro's
temporary equity), Caterpillar 11 (2008-2011), Pfizer 9, ING 6, NVIDIA 4 (FY2016
and FY2017), and 2 or fewer for JPMorgan, UPM, Fortum, Visa, Procter & Gamble,
GoPro and Neste. The Pfizer, ING, UPM, Fortum, Procter & Gamble and Neste
differences are under 0.01% of total assets: rounding in the reported figures.

## 100 companies, mapping v5 (2026-12-18)

The first 50 S&P 500 companies added to the 50 above (ADR 23), on dev.

**Job run.** About 7 minutes, every task passed. The first run on 2026-12-17 failed
in Gold: Archer Daniels Midland has two fiscal years labelled 2012, after moving its
year end from June to December (ADR 24).

**Coverage, FY2019-FY2025, core metrics** (nulls in each year's own report):

| Companies | Company-years x metrics | Nulls, v4 | Nulls, v5 | Found, v5 |
|---|---:|---:|---:|---:|
| The first 50 | 1,902 | 123 | 106 | 94.4% |
| The 50 added | 2,034 | 175 | 106 | 94.8% |

Operating income is 84 of the 106 for the added companies, mostly insurers and other
financial companies without that subtotal. Left: cash of Ameriprise, Apollo and
Gallagher, APA revenue, and a few net income years (features.txt).

**Wrong values corrected** (mapping v5 and the rule `total_equity_below_parent`):
total equity of Agilent (FY2023-FY2025, about -0.3B instead of 5.8-6.7B), ADP
(FY2018-FY2019 in its FY2021 10-K), Allstate (FY2020 in its FY2023 10-K) and Nike
(the original FY2013-FY2016 values, and the liabilities derived from them). The new
error test `total_equity_plausible` finds these four and nothing else; Aflac's FY2021
restatement and the temporary equity of CrowdStrike and GoPro pass.

**Changes to the first 50:** only Nike (equity as above), Caterpillar (net income now
reported, every year) and Target (net income FY2019 and cash, every year). Every
other value of the 12,392 history rows is unchanged.

## 150 companies, mapping v6 (2026-12-18)

The next 50 S&P 500 companies, on dev.

**Job run.** About 7 minutes, every task passed. The first run failed in Gold on two
quality tests, both fixed before this run: Carvana's total equity was quarantined
although its non-controlling interests explain it, and Capital One's FY2010 metrics
were `missing`, because its 10-K had no XBRL and its 10-K/A six days later did. A
later 10-K's 0 for Bank of America's 2008 total assets is now quarantined
(`nonpositive_total`).

**Coverage, FY2019-FY2025, core metrics** (nulls in each year's own report):

| Companies | Company-years x metrics | Nulls, v5 | Nulls, v6 | Found, v6 |
|---|---:|---:|---:|---:|
| The first 100 | 3,936 | 212 | 212 | 94.6% |
| The 50 added | 2,040 | 210 | 136 | 93.3% |

Of the 136: operating income 113 (banks, insurers and REITs without that subtotal),
net income 23 (Booking's own 10-Ks have no ProfitLoss to check against; Broadcom,
Boston Scientific and Cboe have preferred dividends or participating securities),
cash 0.

**Changes.** Mapping v6 only adds values: no value of the 28,644 history rows of the
first 100 companies, nor of the 50 added, changed. It fills net income for AMD,
Ameriprise, Amphenol, Kroger, 3M and Altria in some earlier years.

## Revenue review, mapping v7 (2026-12-18)

A search of the 150 companies for a year whose revenue was far from the year before,
or below another revenue total in the same filing, found five whose revenue concept
was not their total. Each now has company rows:

| Company | Was | Now | Example, M USD |
|---|---|---|---:|
| American Express | Contract revenue: non-interest revenues only | `RevenuesNetOfInterestExpense` | FY2024: 38,825 → 65,949 |
| Camden Property Trust | Contract revenue: the non-lease part, from ASC 842 on | `OperatingLeaseLeaseIncome` | FY2024: 7 → 1,544 |
| Ares Management | `Revenues`, not the statement's total | Contract revenue | FY2024: 3,691 → 3,885 |
| BlackRock | `Revenues` on a smaller line in its FY2024 10-K (FY2022-FY2024) | Contract revenue | FY2022: 11,061 → 17,873 |
| Procter & Gamble | `Revenues` on another line in its FY2014 10-K (FY2012-FY2014) | `SalesRevenueNet` up to FY2018 | FY2012: 28,400 → 82,006 |

The other jumps were real: AMD (Xilinx), Apollo (Athene), Cboe (Bats), Carnival
(2021-2022), Ares (deconsolidated funds, 2015), Fortum (Uniper). AIG's and
Blackstone's negative FY2008 revenues are as reported. A rule in place of the
company rows would have misfired: American Electric Power's contract revenue is
about 2% above its total revenues.

**Changes.** Compared with v6, only the revenue of these five companies changed (71
history rows changed, 1 null filled, 2 added); every other value is the same. Ciena's
FY2018 balance sheet is in the comparison again (ADR 24, ends up to 7 days apart).
