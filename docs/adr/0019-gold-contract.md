# ADR 19: Gold's columns as a contract

**Status:** Accepted
**Date:** 2026-12-17

## Context

The API reads Gold (ADR 18). Until now a model could rename a column or change its
type, and the build would pass. Two more things stood in the way of using Gold
directly:

- `dim_company` had no ticker or country for the 20 ESEF companies, no ticker for
  Exxon, and EDGAR's names in capitals.
- The filter on the current `pipeline_version` was repeated in each model that reads
  Silver. Leaving it out of one would mix versions.

## Options

For names and tickers:

| | A seed copied from the universe | Look them up in the API |
|---|---|---|
| Every user of Gold sees them | Yes | No |
| Kept in step with `config/universe.toml` | By a unit test | Yes |

For the version filter:

| | Staging views | Ephemeral staging models | A macro |
|---|---|---|---|
| Objects added to the Gold schema | Five views | None | None |
| dbt unit tests can mock it with plain rows | Yes | No, SQL only | Yes |

## Decision

- Every Gold model has an enforced dbt contract: each column, with its type, is in
  `models/gold/schema.yml`. A build fails before it replaces a table whose columns
  differ.
- The test `contract_types` compares the exact types with Unity Catalog. dbt's check
  ignores a decimal's precision and scale: on dev it built `decimal(38,4)` against a
  contract of `decimal(38,2)`.
- The seed `companies` (entity ID, ticker, name, country, fiscal-year naming) copies
  the universe, and replaces the seed `fiscal_year_naming` (ADR 17). `dim_company`
  takes the name, ticker and country from it. The name as filed is in the new column
  `filer_name`.
- `models/staging/` has one view per Silver table Gold reads, with the version
  filter. A unit test checks that nothing else in dbt reads Silver.

## Consequences

- Changing a Gold column means changing `schema.yml` too, which shows in review.
- `contract_types` runs after the build. It reports a wrong precision but does not
  prevent it.
- Adding a company means a line in `companies.csv` as well as in the universe.
- `dim_metric` is a seed, which cannot have a contract. Its `column_types` fix the
  types.
- The `fiscal_year_naming` table stays in existing targets until dropped by hand.
