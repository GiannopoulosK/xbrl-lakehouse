-- silver.facts: one row per reported value per filing, from Company Facts (ADR 7),
-- from the Financial Statement Data Sets what Company Facts leaves out (ADR 12), and
-- from ESEF xBRL-JSON reports (ADR 13).
-- Merge key: pipeline_version, fact_key. Insert only: a filing never changes, so a
-- key keeps its first value. A later filing reporting the same period is a new row.
-- {table} is replaced with the quoted catalog.schema.table name (TableDefinition.create).
CREATE TABLE IF NOT EXISTS {table} (
  fact_key          STRING         NOT NULL COMMENT 'SHA-256 of entity, taxonomy, concept, unit, period start, period end and accession number, and the dimensions if any',
  entity_id         STRING         NOT NULL COMMENT 'CIK, 10 digits, or LEI for an ESEF filer',
  taxonomy          STRING         NOT NULL COMMENT 'e.g. us-gaap, dei, ifrs-full, esef_cor; ext for a custom concept the filer defined',
  concept           STRING         NOT NULL COMMENT 'e.g. NetIncomeLoss',
  unit              STRING         NOT NULL COMMENT 'e.g. USD, shares, USD/shares',
  dimensions        STRING         COMMENT 'Axis=Member pairs separated by ;, as the data sets state them, e.g. ProductOrService=SalesAndOtherOperatingRevenue; for ESEF sorted by axis, without prefixes. Null for a fact without dimensions, as every Company Facts fact is',
  period_start      DATE           COMMENT 'Null for instants (balance sheet values). For a data sets fact, derived from the end date and the number of quarters',
  period_end        DATE           NOT NULL COMMENT 'Last day of the period, or the date of an instant',
  accession_number  STRING         NOT NULL COMMENT 'Filing that reported the value: accession number, or ESEF filing ID. Joins to silver.filings',
  value             DECIMAL(38,10) COMMENT 'Value as reported, in full units',
  period_type       STRING         COMMENT 'duration or instant',
  form_type         STRING         COMMENT 'Form of the reporting filing, as EDGAR states it; ESEF annual report for ESEF',
  filed_date        DATE           COMMENT 'Filing date of the reporting filing',
  fiscal_year       INT            COMMENT 'EDGAR fy: fiscal year of the filing, not of the value. Never used to label periods. Null for ESEF',
  fiscal_period     STRING         COMMENT 'EDGAR fp: FY, Q1, Q2 or Q3 of the filing, not of the value. Null for ESEF',
  frame             STRING         COMMENT 'EDGAR calendar frame, e.g. CY2024, on one fact per period only',
  concept_label     STRING         COMMENT 'Label of the concept in the taxonomy. Null for ESEF: xBRL-JSON has no labels',
  source_file_path  STRING         COMMENT 'Landed file the row was parsed from',
  file_sha256       STRING         COMMENT 'SHA-256 of that file',
  ingest_run_id     STRING         COMMENT 'Downloader run that landed the file',
  pipeline_version  INT            NOT NULL COMMENT 'Version of the Silver logic that wrote the row',
  updated_at        TIMESTAMP      COMMENT 'When the row was inserted'
)
USING DELTA
COMMENT 'One row per value reported in a filing, from EDGAR Company Facts, the Financial Statement Data Sets and ESEF reports'
