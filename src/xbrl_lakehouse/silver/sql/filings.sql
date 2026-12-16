-- silver.filings: one row per EDGAR filing of an entity (ADR 6), and per ESEF
-- annual report kept by the downloader (ADR 13).
-- Merge key: pipeline_version, entity_id, accession_number.
-- {table} is replaced with the quoted catalog.schema.table name (TableDefinition.create).
CREATE TABLE IF NOT EXISTS {table} (
  entity_id                STRING    NOT NULL COMMENT 'CIK, 10 digits, or LEI for an ESEF filer',
  accession_number         STRING    NOT NULL COMMENT 'EDGAR accession number, or the filings.xbrl.org filing ID of an ESEF report',
  form_type                STRING    COMMENT 'Form as filed, e.g. 10-K or 10-K/A; ESEF annual report for ESEF',
  base_form                STRING    COMMENT 'Form without /A, e.g. 10-K',
  is_amendment             BOOLEAN   COMMENT 'True for /A forms',
  amends_accession         STRING    COMMENT 'Derived for amended 10-K, 10-Q and similar periodic reports: the latest original with the same base form and report date, filed on or before the amendment. EDGAR does not state it',
  filing_date              DATE      COMMENT 'Date the filing was made public',
  filing_date_source       STRING    COMMENT 'Where filing_date comes from: edgar_filing_date, or for ESEF xbrl_filings_published (the publication date filings.xbrl.org records) or xbrl_filings_date_added (when the site added it). Null in EDGAR rows loaded before the column existed',
  acceptance_at            TIMESTAMP COMMENT 'When EDGAR accepted it (UTC)',
  report_date              DATE      COMMENT 'Reporting period end: fiscal year or quarter end for 10-K and 10-Q',
  act                      STRING    COMMENT 'Securities act, e.g. 34',
  file_number              STRING    COMMENT 'SEC file number',
  items                    STRING    COMMENT '8-K items, comma separated',
  size_bytes               BIGINT    COMMENT 'Size of the whole filing',
  is_xbrl                  BOOLEAN   COMMENT 'Filing has XBRL data',
  is_inline_xbrl           BOOLEAN   COMMENT 'Filing has inline XBRL',
  primary_document         STRING    COMMENT 'Main document file name',
  primary_doc_description  STRING    COMMENT 'Its description',
  filing_url               STRING    COMMENT 'EDGAR index page of the filing, or the filings.xbrl.org viewer of an ESEF report',
  source_file_path         STRING    COMMENT 'Landed file the row was parsed from',
  file_sha256              STRING    COMMENT 'SHA-256 of that file',
  ingest_run_id            STRING    COMMENT 'Downloader run that landed the file',
  pipeline_version         INT       NOT NULL COMMENT 'Version of the Silver logic that wrote the row',
  updated_at               TIMESTAMP COMMENT 'When the row was last inserted or changed'
)
USING DELTA
COMMENT 'One row per EDGAR filing of an entity, from its submissions files, and per ESEF annual report'
