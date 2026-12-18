# XBRL lakehouse

A lakehouse of company financial statements, built on Databricks Free Edition. It
downloads the machine-readable (XBRL) annual reports that US companies file with the SEC
and EU companies publish under ESEF. It maps the thousands of concepts companies use to a
few comparable figures, such as revenue, net income and total assets, and keeps every
version of every figure that a filing ever reported.

**Live site: [xbrl-lakehouse.onrender.com](https://xbrl-lakehouse.onrender.com)**. It
runs on free plans, so the first page can take up to a minute while the server wakes up.

**Blog: [how it is built](https://giannopoulosk.github.io/xbrl-lakehouse/)**, starting
with the architecture and the data model.

![Apple's figures on the site: six metrics by fiscal year](docs/images/company.png)

## What it does

- **Collects filings** from three public sources: [SEC EDGAR](https://www.sec.gov/edgar)
  for S&P 500 companies, [filings.xbrl.org](https://filings.xbrl.org) for EU companies,
  and the [ECB](https://data.ecb.europa.eu) for euro exchange rates.
- **Maps concepts to metrics.** A filer can report revenue under a dozen different tags,
  and banks, insurers and REITs differ again. A versioned mapping table gives each
  concept a priority, a confidence and a written reason, with company-specific rows
  where a filer's tags mean something else.
- **Keeps the history.** Every figure is stored once per filing that reported it, so you
  can ask for the latest value, the value as first reported, or what was known on any
  past date.
- **Records quality problems instead of hiding them.** Facts that fail a rule are
  quarantined with the reason. Missing figures are explicit nulls with a reason, and
  tests fail the build when the numbers don't add up.
- **Traces every figure to its source.** You can follow any value back to the concept
  it was reported as, the mapping row that chose it, the filing, and the downloaded file
  with its SHA-256.
- **Compares across standards and currencies.** US GAAP and IFRS companies sit side by
  side, converted to euros at ECB reference rates.

| Comparison in EUR | A figure and where it comes from |
|---|---|
| ![Revenue of Apple, Microsoft, Novo Nordisk and ASML in EUR](docs/images/compare.png) | ![GoPro's FY2025 net income, traced to an amended 10-K and the downloaded file](docs/images/lineage.png) |

## In numbers

| As of 18 December 2026 | |
|---|---|
| Companies | 150: 130 from the S&P 500, 20 from the EU |
| Filings parsed | 14,818, filed from 2009 to 2026 |
| Facts in Silver | 3.5 million |
| Figures in Gold | 18,433 latest values, 44,434 reported versions, 1,945 revised after their first report |
| Coverage | About 94% of the core figures for FY2019 to FY2025, with a reason for each one missing |
| Pipeline run | About 8 minutes, from new files to tested Gold |
| Tests | About 700 Python tests, plus dbt unit and data tests |
| Running cost | €0: Databricks Free Edition, Neon and Render free plans |

## Architecture

```mermaid
flowchart TB
    subgraph sources[Public sources]
        direction TB
        sec[SEC EDGAR<br/>Company Facts, submissions,<br/>Financial Statement Data Sets]
        esef[filings.xbrl.org<br/>ESEF annual reports]
        ecb[ECB<br/>euro reference rates]
    end
    dl[Downloader, a Python CLI]
    subgraph dbx[Databricks Free Edition]
        direction LR
        landing[(Landing volume<br/>raw files, manifests)]
        bronze[Bronze<br/>whole files, hashed]
        silver[Silver<br/>facts, filings, metric values,<br/>quarantine]
        gold[Gold<br/>star schema, built by dbt]
        landing --> bronze --> silver --> gold
    end
    subgraph hosting[Public site, free plans]
        direction LR
        pg[(Postgres on Neon<br/>copy of Gold)]
        site[FastAPI and React<br/>on Render]
        pg --> site
    end
    sources --> dl --> dbx
    dbx -- make sync --> hosting
```

| Layer | What happens there |
|---|---|
| Download | A Python CLI fetches only what changed and writes a manifest per run ([ADR 2](docs/adr/0002-downloader-location.md), [ADR 3](docs/adr/0003-ingest-manifest.md)). |
| Bronze | Auto Loader keeps each file whole, with its hash and source; nothing is parsed ([ADR 5](docs/adr/0005-bronze-loading.md)). |
| Silver | PySpark parses facts and filings and merges them on their keys. Quality rules quarantine bad facts, and the mapping resolves one value per company, metric and period ([ADR 6](docs/adr/0006-silver-loading.md) to [ADR 9](docs/adr/0009-quality-rules.md)). |
| Gold | dbt builds the dimensional model with enforced column contracts, unit tests and data tests ([ADR 10](docs/adr/0010-gold-filing-history.md), [ADR 19](docs/adr/0019-gold-contract.md)). |
| Site | `make sync` copies Gold to Postgres. One Docker image serves the API and the web app ([ADR 22](docs/adr/0022-hosted-site-on-postgres.md)). |

A Databricks Asset Bundle deploys the job, schemas and volumes, so the same code runs
in a personal dev target and a demo target ([ADR 4](docs/adr/0004-workspace-objects-in-code.md)).
GitHub Actions runs the checks on every pull request, and again before it deploys
each push to `main`.

## Data model

Gold is a star schema around one fact table, `fct_financials_history`. Its grain is
one row per company, metric, fiscal period and the filing that reported it. The
other facts are views of it: the latest value, the value as first reported, and
`financials_as_of(date)`, which returns what had been published by a given date.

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
        string currency
        string null_reason
        string accession_number
        date filed_date
        int version_seq
        string mapping_id FK
        string concept
        string file_sha256
    }
    fct_financials {
        string financial_key PK
        string history_key FK
        decimal value
        decimal original_value
        boolean is_revised
        int version_count
    }
    fct_financials_original {
        string history_key PK
        decimal value
        date filed_date
    }
    mart_company_comparison {
        string financial_key PK
        string entity_id FK
        int fiscal_year_label
        decimal value
        decimal eur_value
        decimal eur_rate
        string rate_basis
    }
    dim_company {
        string entity_id PK
        string name
        string ticker
        string country
        string reporting_standard
    }
    dim_metric {
        string metric PK
        string definition
        string role
    }
    dim_mapping {
        string mapping_id PK
        int mapping_version PK
        string concept
        int priority
        string mapping_confidence
        string mapping_rationale
    }
    dim_period {
        string entity_id PK
        int fiscal_year_label PK
        date period_start
        date period_end
    }
    rpt_mapping_coverage {
        string entity_id FK
        int fiscal_year_label
        string metric
        string coverage_status
        string null_reason
    }
```

The metrics are revenue, operating income, net income, total assets, total liabilities
and cash, plus total equity and total liabilities and equity, which are used to check
the balance sheet. Every column has a type and a description in
[`dbt/models/gold/schema.yml`](dbt/models/gold/schema.yml), and the build fails if a
model drifts from it.

## Worth a closer look

- **The mapping is data, not code.** [`metric_mapping.csv`](src/xbrl_lakehouse/silver/mapping/metric_mapping.csv)
  has one row per concept and metric, with a priority, a confidence and a rationale.
  A test pins the hash of each released version, so the mapping can't change without
  a new version number ([ADR 8](docs/adr/0008-metric-mapping-and-resolution.md)).
- **History over overwrites.** When a company amends a 10-K, the old figure stays, and
  the site shows both versions with the filing that changed it. The as-of query
  answers "what did we know on 30 June?" ([ADR 10](docs/adr/0010-gold-filing-history.md)).
- **Checks that compare figures with each other.** A total equity that doesn't
  balance, a stand-in for net income that doesn't reconcile, or zero total assets is
  quarantined with the reason, not loaded ([ADR 9](docs/adr/0009-quality-rules.md),
  [`quality/rules.py`](src/xbrl_lakehouse/quality/rules.py)).
- **Schemas in code.** Silver tables are SQL DDL files with a comment on every column,
  and Gold columns are dbt contracts ([ADR 11](docs/adr/0011-additive-table-changes.md),
  [ADR 19](docs/adr/0019-gold-contract.md)).
- **Reruns change nothing.** `make idempotency` snapshots every Silver and Gold table,
  runs the job again on the same input and compares the checksums.
- **Real filings are messy.** The [validation log](docs/validation-log.md) records what
  each batch of companies turned up. Some examples: a filer that tagged accumulated
  other comprehensive income as total equity, a zero for a bank's total assets, a REIT
  whose revenue tag covered only 1% of its rent, and a company that changed its
  fiscal year end.

## Limits

- 150 companies so far. The rest of the S&P 500 is downloaded in batches of 50, by
  hand; nothing runs on a schedule yet. The 20 EU companies were chosen by hand.
- Annual reports only (10-K and ESEF annual reports), and six core metrics.
- Banks, insurers and REITs usually have no operating income subtotal, so that figure is
  null for them, with the reason.
- The site serves a copy of the development data, synced by hand after each run.
- Planned but not built: a scheduled run with alerts, a Databricks dashboard, and
  questions answered from the report text with citations.

## Running it

You need a [Databricks Free Edition](https://www.databricks.com/learn/free-edition)
workspace, [uv](https://docs.astral.sh/uv/) and Node 22.

```sh
make install                          # Python 3.12 environment and pre-commit hooks
cp .env.example .env                  # then fill in the Databricks host and token,
                                      # and a contact for the SEC's User-Agent
make bootstrap                        # catalog and landing volume, once per workspace
make ingest LIMIT=50                  # 50 US companies, the EU ones, ECB rates
make deploy TARGET=dev && make run TARGET=dev
make app                              # API and site on http://localhost:5180
```

[docs/operations.md](docs/operations.md) covers each step, rebuilding from Bronze,
and hosting the site for free. `make help` lists every command.

## Repository

| Path | Contents |
|---|---|
| [`src/xbrl_lakehouse/`](src/xbrl_lakehouse) | The Python package: `ingest` (downloader), `bronze`, `silver`, `quality`, `api`, `serving` (the sync), `integrations` (SEC, ESEF, ECB, Databricks, Postgres clients) |
| [`dbt/`](dbt) | Gold: models, contracts, unit tests, data tests, seeds |
| [`web/`](web) | The React app (TypeScript, Vite) |
| [`resources/`](resources), [`databricks.yml`](databricks.yml) | The Databricks Asset Bundle |
| [`config/universe.toml`](config/universe.toml) | The companies |
| [`docs/adr/`](docs/adr) | Architecture decision records |
| [`notebooks/`](notebooks) | The lineage walkthrough |
| [`tests/`](tests) | Unit and Spark tests on frozen filing fixtures |

## Decisions

Each design choice that had a real alternative has a short ADR.

| ADR | Decision |
|---|---|
| [1](docs/adr/0001-platform-and-spike-results.md) | Databricks Free Edition with Unity Catalog, serverless jobs and a SQL warehouse; what the spike verified |
| [2](docs/adr/0002-downloader-location.md) | Downloads run outside Databricks, as a CLI |
| [3](docs/adr/0003-ingest-manifest.md) | A manifest per download run; unchanged files are not uploaded again |
| [4](docs/adr/0004-workspace-objects-in-code.md) | Schemas, volumes and jobs in a Databricks Asset Bundle, per target |
| [5](docs/adr/0005-bronze-loading.md) | Bronze keeps whole files with their hash and source, loaded by Auto Loader |
| [6](docs/adr/0006-silver-loading.md) | Silver merges each streamed batch on its keys |
| [7](docs/adr/0007-silver-facts.md) | Every fact of every concept is parsed; choosing is left to the mapping |
| [8](docs/adr/0008-metric-mapping-and-resolution.md) | A versioned mapping table with priorities, confidence and company rows |
| [9](docs/adr/0009-quality-rules.md) | Quality rules as data: quarantine with a reason, results in a table |
| [10](docs/adr/0010-gold-filing-history.md) | Gold in dbt: every reported version, the latest, the original and as of a date |
| [11](docs/adr/0011-additive-table-changes.md) | DDL files define tables; missing columns are added in place |
| [12](docs/adr/0012-financial-statement-data-sets.md) | The SEC's Financial Statement Data Sets for figures Company Facts leaves out |
| [13](docs/adr/0013-esef-download.md) | ESEF reports from filings.xbrl.org, keeping the English copy of each |
| [14](docs/adr/0014-esef-facts-and-ifrs-mapping.md) | ESEF facts in Silver and the IFRS mapping |
| [15](docs/adr/0015-exchange-rates-and-eur-comparison.md) | EUR at the ECB closing rate for balance sheets and the yearly average for income |
| [16](docs/adr/0016-column-renames.md) | Column names aligned across layers |
| [17](docs/adr/0017-fiscal-year-naming.md) | Fiscal years named by their end or start, per company |
| [18](docs/adr/0018-api-and-web-app.md) | An API and a web app over Gold |
| [19](docs/adr/0019-gold-contract.md) | Gold's columns are an enforced contract |
| [20](docs/adr/0020-api-over-the-warehouse.md) | The API binds every parameter and caches answers briefly |
| [21](docs/adr/0021-web-app.md) | React, TypeScript and Vite, with types generated from the API |
| [22](docs/adr/0022-hosted-site-on-postgres.md) | The public site reads a copy of Gold in Postgres, on free plans |
| [23](docs/adr/0023-universe-from-the-sp500.md) | The US companies are the S&P 500, downloaded in batches |
| [24](docs/adr/0024-two-years-with-one-label.md) | A company that changes its year end gets one comparable year per label |

## Data and license

The figures come from SEC EDGAR (public), filings.xbrl.org and the European Central
Bank's euro reference rates. They are shown as reported, without warranty, and
are not investment advice.

The code is under the [MIT License](LICENSE).
