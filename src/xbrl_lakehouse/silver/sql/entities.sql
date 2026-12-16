-- silver.entities: one row per reporting entity (ADR 6): EDGAR filers from their
-- submissions files, ESEF filers from their reports and the index (ADR 13).
-- Merge key: pipeline_version, entity_id.
-- {table} is replaced with the quoted catalog.schema.table name (TableDefinition.create).
CREATE TABLE IF NOT EXISTS {table} (
  entity_id               STRING    NOT NULL COMMENT 'CIK, 10 digits, or LEI for an ESEF filer',
  name                    STRING    COMMENT 'Current name',
  tickers                 ARRAY<STRING> COMMENT 'Current tickers',
  exchanges               ARRAY<STRING> COMMENT 'Exchange of each ticker',
  fiscal_year_end         STRING    COMMENT 'MMDD as EDGAR reports it now. For 52/53-week years it is the date for the current year and moves by a few days from year to year',
  entity_type             STRING    COMMENT 'EDGAR entity type, e.g. operating',
  sic                     STRING    COMMENT 'Standard Industrial Classification code',
  sic_description         STRING    COMMENT 'SIC description',
  filer_category          STRING    COMMENT 'e.g. Large accelerated filer',
  state_of_incorporation  STRING    COMMENT 'State or country code',
  country                 STRING    COMMENT 'Business address country: US unless EDGAR marks it foreign. Null for ESEF filers',
  lei                     STRING    COMMENT 'Legal Entity Identifier, when EDGAR has one',
  former_names            ARRAY<STRUCT<name: STRING, from_date: DATE, to_date: DATE>> COMMENT 'Earlier names and when they applied',
  source_file_path        STRING    COMMENT 'Landed file the row was parsed from',
  file_sha256             STRING    COMMENT 'SHA-256 of that file',
  ingest_run_id           STRING    COMMENT 'Downloader run that landed the file',
  pipeline_version        INT       NOT NULL COMMENT 'Version of the Silver logic that wrote the row',
  updated_at              TIMESTAMP COMMENT 'When the row was last inserted or changed'
)
USING DELTA
COMMENT 'One row per reporting entity, from its latest submissions file or ESEF report'
