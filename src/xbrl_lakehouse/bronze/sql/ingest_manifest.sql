-- ops.ingest_manifest: one row per file a downloader run checked (ADR 3, ADR 5).
-- Written by the Bronze task from the manifest files, so defined here. Append only.
-- {table} is replaced with the quoted catalog.schema.table name (TableDefinition.create).
CREATE TABLE IF NOT EXISTS {table} (
  ingest_run_id   STRING    COMMENT 'Downloader run',
  source          STRING    COMMENT 'Source system, e.g. edgar',
  dataset         STRING    COMMENT 'submissions, submissions_history or companyfacts',
  entity_id       STRING    COMMENT 'CIK, 10 digits',
  source_url      STRING    COMMENT 'URL the file was downloaded from',
  path            STRING    COMMENT 'Landed file in the volume. Null when the file was unchanged and not uploaded',
  sha256          STRING    COMMENT 'SHA-256 the downloader computed',
  size_bytes      BIGINT    COMMENT 'File size',
  last_modified   STRING    COMMENT 'HTTP Last-Modified, when the source sends one',
  fetched_at      TIMESTAMP COMMENT 'When the file was downloaded',
  status          STRING    COMMENT 'uploaded, or unchanged: same SHA-256 as the last upload from that URL',
  _rescued_data   STRING    COMMENT 'Fields not in the expected manifest schema, as JSON. Null when there were none',
  manifest_path   STRING    NOT NULL COMMENT 'Manifest file the row came from',
  loaded_at       TIMESTAMP COMMENT 'When this row was loaded'
)
USING DELTA
COMMENT 'One row per file a downloader run checked, from the manifest files in the landing volume'
