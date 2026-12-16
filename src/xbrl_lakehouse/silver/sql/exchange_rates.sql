-- silver.exchange_rates: one row per currency and day, the ECB euro reference
-- rate (ADR 15). From the yearly rates files in bronze.ecb_exr.
-- Merge key: pipeline_version, currency, rate_date.
-- {table} is replaced with the quoted catalog.schema.table name (TableDefinition.create).
CREATE TABLE IF NOT EXISTS {table} (
  currency          STRING        NOT NULL COMMENT 'ISO 4217 code of the quoted currency, e.g. USD',
  rate_date         DATE          NOT NULL COMMENT 'Day of the reference rate. The ECB publishes rates on TARGET working days only',
  rate              DECIMAL(20,8) NOT NULL COMMENT 'Units of the currency per 1 EUR, as the ECB states it. A value in the currency divided by it is the value in EUR',
  source_file_path  STRING        COMMENT 'Landed file the row was parsed from',
  file_sha256       STRING        COMMENT 'SHA-256 of that file',
  ingest_run_id     STRING        COMMENT 'Downloader run that landed the file',
  pipeline_version  INT           NOT NULL COMMENT 'Version of the Silver logic that wrote the row',
  updated_at        TIMESTAMP     COMMENT 'When the row was last inserted or changed'
)
USING DELTA
COMMENT 'One row per currency and day: the ECB euro foreign exchange reference rate'
