---
date: 2026-12-18
authors: [konstantinos]
categories: [Data modelling]
slug: data-model
---

# A star schema for figures that change

A company's net income for a year is not one number. The annual report states it,
the next two annual reports state it again as comparatives, and an amendment can
change it. GoPro's 10-K for 2025, filed in March 2026, reported a net loss of
$93.5 million. A 10-K/A in October 2026 changed it to $92.6 million. Both are facts:
the first was what anyone could know in June, the second is what we know now.

This post is about the model in the Gold layer, built so that question has an answer.

<!-- more -->

## The grain: one row per filing

The fact table, `fct_financials_history`, has one row per **company, metric, fiscal
period and filing that reported it**. GoPro's 2025 net income has two rows: one for
the 10-K and one for the 10-K/A. Apple's 2023 revenue has three, from the 10-Ks for
2023, 2024 and 2025.

Each row carries:

- the value and its currency, or a null and the reason (`not_reported`, `conflict`);
- the filing: accession number, form, filing date, whether it is an amendment, and
  whether the period is the filing's own year or a comparative;
- `version_seq`, the order of the filings for that figure, and `value_changed`;
- where the value came from: the concept, the mapping row and its version, the
  Silver fact, and the downloaded file with its SHA-256.

Nothing is updated in place. A new filing adds rows.

## Three ways to read one table

Two kinds of time meet in this table. **Valid time** is the fiscal period the figure
describes. **Knowledge time** is the filing date, when the figure became public.
Every question is a filter on one or both:

| Question | Where | Rule |
|---|---|---|
| What is the figure now? | `fct_financials` (view) | The highest `version_seq`, except that a null never replaces a value |
| What did the company first say? | `fct_financials_original` (view) | The earliest filing whose own fiscal year it is |
| What was known on a date? | `financials_as_of(date)` (table function) | The latest version with `filed_date <= date` |

For GoPro's 2025 net income these give −92.6 million, −93.5 million, and on 30 June
2026, −93.5 million. The latest view also carries the original value and an
`is_revised` flag, which the site shows as a small R beside a figure.

A restated comparative counts as a revision too. A 10-K for 2024 can restate 2023,
for example after a divestment. The original for 2023 is still the 10-K for 2023, so
the site shows 2023 as revised, with the 2024 filing as the one that changed it.

## Why not SCD type 2

Slowly changing dimensions type 2 track changes to *dimension* attributes, such as a
customer's address, with effective dates. Here the dimensions barely change. The
*facts* are what get restated. A fact table with an explicit knowledge-time column is
the bitemporal pattern, and it needs no end dates: the next version's filing date
closes the previous one, and every as-of question is one filter.

`dim_company` is type 1. It keeps the current name and ticker, because a company's
name has no bearing on which figures it reported.

## Tall, not wide

The fact table has one row per metric, not a column per metric. A wide table would
read more naturally, but each figure has its own filing, its own concept, its own
null reason and its own lineage, and those don't fit side by side. Adding a metric
adds rows, not columns. The API and the site pivot to years across, which is the
easy direction.

## The model

```mermaid
erDiagram
    dim_company ||--o{ fct_financials_history : "entity_id"
    dim_metric ||--o{ fct_financials_history : "metric"
    dim_mapping ||--o{ fct_financials_history : "mapping_id, mapping_version"
    fct_financials_history ||--o| fct_financials : "latest version"
    fct_financials_history ||--o| fct_financials_original : "first report"
    fct_financials ||--o| mart_company_comparison : "financial_key"
    dim_period ||--o{ mart_company_comparison : "entity_id, fiscal_year_label"
    dim_company ||--o{ rpt_mapping_coverage : "entity_id"

    fct_financials_history {
        string history_key PK
        string entity_id FK
        string metric FK
        date period_end
        int fiscal_year_label
        decimal value
        string null_reason
        string accession_number
        date filed_date
        int version_seq
        string mapping_id FK
        string file_sha256
    }
    fct_financials {
        string financial_key PK
        string history_key FK
        decimal original_value
        boolean is_revised
    }
    fct_financials_original {
        string history_key PK
    }
    mart_company_comparison {
        string financial_key PK
        decimal eur_value
        decimal eur_rate
        string rate_basis
    }
    dim_company {
        string entity_id PK
        string name
        string ticker
        string reporting_standard
    }
    dim_metric {
        string metric PK
        string role
    }
    dim_mapping {
        string mapping_id PK
        int mapping_version PK
        int priority
        string mapping_rationale
    }
    dim_period {
        string entity_id PK
        int fiscal_year_label PK
        date period_end
    }
    rpt_mapping_coverage {
        string entity_id FK
        int fiscal_year_label
        string metric
        string coverage_status
    }
```

The dimensions:

- **`dim_company`** is conformed across both sources. A US company's ID is its SEC
  CIK and an EU company's is its LEI. The reporting standard, US GAAP or IFRS, comes
  from the taxonomy of the company's own values.
- **`dim_metric`** lists the eight metrics and their role: six core figures, total
  equity as a supporting one, and total liabilities and equity, which is only used
  to check the balance sheet.
- **`dim_mapping`** holds every version of the mapping table, with the reason each
  concept was chosen. The site shows that reason beside each figure.
- **`dim_period`** has one row per company and fiscal year, with its dates. A fiscal
  year is named by the company's convention: most by the year it ends in, a few by
  the year it starts in.

## Two tables built for reading

`mart_company_comparison` is the presentation layer: one row per company, metric
and fiscal year, in the reporting currency and in euros. Balance-sheet figures use the
ECB rate of the period end, and income-statement figures use the average of the
year's daily rates. The rate, its basis and its date sit beside every converted
value, because a converted figure is not a reported one.

`rpt_mapping_coverage` answers *what is missing, and why*: for each company, year and
metric, the concept chosen, a derived value, or the reason for a null, and whether a
later filing filled the gap.

## Contracts and tests

Every Gold column has a type and a description in dbt's `schema.yml`, and the contract
is enforced: a model whose columns drift fails before it replaces the table. Unit
tests pin the rules with fixtures, such as which of two years with one label the
comparison keeps when a company changes its year end. Data tests check the figures
against each other. One checks that assets equal liabilities plus equity, as a
warning. Another checks that total equity is plausible against the balance sheet,
and that one fails the job.

## Where it departs from the textbook

- **The fact table carries its lineage.** Kimball would keep a fact table narrow.
  This one has the concept, the mapping version, the filing and the file hash on
  every row, because tracing a figure to its source is one of the main questions it
  answers.
- **Keys are natural, or hashes of natural keys.** CIKs, LEIs and accession numbers
  are stable, and hash keys are identical on every rebuild. Integer surrogate keys
  would add a lookup without adding anything.
- **There is no calendar date dimension.** Companies' fiscal years end in different
  months, so `dim_period` is per company. The comparison lines companies up by fiscal
  year label and says that their years end in different months.
- **Two of the three fact tables are views.** The history table is the only stored
  fact; the latest and original views are rules over it. That keeps them from
  disagreeing.

The [code](https://github.com/GiannopoulosK/xbrl-lakehouse) has the dbt models in
`dbt/models/gold/`, and the [site](https://xbrl-lakehouse.onrender.com) shows GoPro's
revision on its home page.
