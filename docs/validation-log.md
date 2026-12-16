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
