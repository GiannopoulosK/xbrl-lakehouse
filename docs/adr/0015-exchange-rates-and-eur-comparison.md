# ADR 15: ECB reference rates and the EUR comparison

**Status:** Accepted
**Date:** 2026-12-16

## Context

The slice reports in USD (the US companies and TotalEnergies), EUR (Heineken,
KONE) and DKK (Novo Nordisk, Carlsberg). The spec asks for
`gold.mart_company_comparison`, which compares companies in their reporting
currency and in EUR. One of its Must criteria is a US and an EU company compared
on the core metrics in EUR. Values stay in the reporting currency everywhere
else: a converted figure is not a reported figure.

The ECB publishes a euro reference rate for about 30 currencies on every TARGET
working day, free and without a key:

- The ECB Data Portal's SDMX REST API serves any slice of the EXR dataset as CSV.
  One calendar year of every currency's daily rates (`D..EUR.SP00.A`, with
  `detail=dataonly`) is about 440 KB, one line per currency and day. A year that
  has not started answers an empty 200. Conditional requests get a 304, but
  Last-Modified is the time the whole dataset was last updated, so it changes
  every working day for every year.
- The ECB website also has `eurofxref-hist.zip`: the full history since 1999, one
  wide CSV of about 600 KB zipped. It changes every working day.

## Options

What to download:

| | One file per year (Data Portal) | Full history (eurofxref-hist.zip) |
|---|---|---|
| Daily download | The current year only, once past years are complete | The whole history |
| Bronze growth | A few hundred KB a day | The full history again, every working day |
| Format | Long CSV: currency, date, value | Wide CSV, a ZIP to open in the downloader |
| Same pattern as | ESEF yearly index files | Nothing else |

Which rate converts a value:

| | Period-end rate for everything | Closing rate for instants, average for durations |
|---|---|---|
| Balance sheet | Correct (IAS 21 closing rate) | Same |
| Income statement | One day's rate for a year of flows | The average over the fiscal year, as IAS 21 allows for translation |
| Work | One join | An average per value over its own fiscal year |

## Decision

- **Source:** a third download source, `ecb`, one file per calendar year from the
  Data Portal (`EcbClient`, `EcbIngestionService`). Files land at
  `ecb/{date}/{run}/exr_{year}.csv` with `entity_id` "all", from 1999 (when the
  reference rates start). A year is not asked for again once a copy was fetched
  after it ended. Before that, a new download is uploaded only if its hash
  changed, as for every other file.
- **Bronze:** `bronze.ecb_exr`, one row per landed file, like the other sources.
  The Bronze quality rules cover it.
- **Silver:** `silver.exchange_rates`, one row per currency and day (merge key
  `pipeline_version, currency, rate_date`), from the `ecb` stream. A newer file's
  rate replaces an older one. Only the daily reference rates against the euro
  are kept, and a day without a value (NaN) is dropped.
- **Gold:** `gold.mart_company_comparison`, one row per company, metric and
  fiscal year, from `fct_financials` (the latest value):
  - instant metrics use the closing rate: the rate of the period end, or of the
    last working day before it, up to 7 days back;
  - duration metrics use the arithmetic mean of the daily rates over the fiscal
    year, if those rates cover it (first and last within 7 days of its start and
    end);
  - the EUR value is the value divided by the rate (the ECB quotes units of the
    currency per euro), to the cent. A value in EUR is not converted;
  - without a rate, the EUR value is null. The rate, its basis, its date and the
    number of rates averaged sit beside each value.
- Other Gold tables and Silver stay in the reporting currency.

## Consequences

- The first `make ingest SOURCES=ecb` downloads 28 years, about 12 MB. After that
  a run asks for the current year only, and lands it again on each working day
  that adds a rate.
- The average is the mean of published daily rates, weighted equally. It is not
  the rate a company used in its own translation, so EUR figures are for
  comparison and do not match a company's own EUR disclosures.
- A currency the ECB does not quote, or one it stopped quoting (it suspended the
  rouble in 2022), has no EUR value. Nothing in the slice is affected.
- Values for years before 1999 cannot be converted. No metric value is that old.
