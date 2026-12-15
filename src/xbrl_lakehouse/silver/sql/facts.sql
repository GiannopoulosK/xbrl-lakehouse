-- silver.facts: one row per reported value per filing, from Company Facts (ADR 7).
-- Merge key: pipeline_version, fact_key. Insert only: a filing never changes, so a
-- key keeps its first value. A later filing reporting the same period is a new row.
-- {table} is replaced with the quoted catalog.schema.table name (TableDefinition.create).
CREATE TABLE IF NOT EXISTS {table} (
  fact_key          STRING         NOT NULL COMMENT 'SHA-256 of entity, taxonomy, concept, unit, period start, period end and accession number',
  entity_id         STRING         NOT NULL COMMENT 'CIK, 10 digits',
  taxonomy          STRING         NOT NULL COMMENT 'e.g. us-gaap, dei, ifrs-full',
  concept           STRING         NOT NULL COMMENT 'e.g. NetIncomeLoss',
  unit              STRING         NOT NULL COMMENT 'e.g. USD, shares, USD/shares',
  period_start      DATE           COMMENT 'Null for instants (balance sheet values)',
  period_end        DATE           NOT NULL COMMENT 'Last day of the period, or the date of an instant',
  accession_number  STRING         NOT NULL COMMENT 'Filing that reported the value. Joins to silver.filings',
  value             DECIMAL(38,10) COMMENT 'Value as reported, in full units',
  period_type       STRING         COMMENT 'duration or instant',
  form_type         STRING         COMMENT 'Form of the reporting filing, as EDGAR states it in Company Facts',
  filed_date        DATE           COMMENT 'Filing date of the reporting filing',
  fiscal_year       INT            COMMENT 'EDGAR fy: fiscal year of the filing, not of the value. Never used to label periods',
  fiscal_period     STRING         COMMENT 'EDGAR fp: FY, Q1, Q2 or Q3 of the filing, not of the value',
  frame             STRING         COMMENT 'EDGAR calendar frame, e.g. CY2024, on one fact per period only',
  concept_label     STRING         COMMENT 'Label of the concept in the taxonomy',
  source_file_path  STRING         COMMENT 'Landed file the row was parsed from',
  file_sha256       STRING         COMMENT 'SHA-256 of that file',
  ingest_run_id     STRING         COMMENT 'Downloader run that landed the file',
  pipeline_version  INT            NOT NULL COMMENT 'Version of the Silver logic that wrote the row',
  updated_at        TIMESTAMP      COMMENT 'When the row was inserted'
)
USING DELTA
COMMENT 'One row per value reported in a filing, from EDGAR Company Facts'
