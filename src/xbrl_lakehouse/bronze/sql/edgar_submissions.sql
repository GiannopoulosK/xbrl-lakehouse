-- bronze.edgar_submissions: one row per landed submissions or history file (ADR 5).
-- Append only, from Auto Loader. Only columns Spark always fills are NOT NULL:
-- nothing in a file may stop the load.
-- {table} is replaced with the quoted catalog.schema.table name (TableDefinition.create).
CREATE TABLE IF NOT EXISTS {table} (
  file_path         STRING    NOT NULL COMMENT 'Landed file, as the volume path the downloader records. Joins to ops.ingest_manifest.path',
  dataset           STRING    COMMENT 'submissions or submissions_history, from the file name. Null if the path is outside the landing layout',
  entity_id         STRING    COMMENT 'CIK, 10 digits, from the file name',
  ingest_date       DATE      COMMENT 'Download date, from the path',
  ingest_run_id     STRING    COMMENT 'Downloader run, from the path',
  size_bytes        BIGINT    COMMENT 'File size',
  sha256            STRING    NOT NULL COMMENT 'SHA-256 of the exact landed bytes',
  content           STRING    COMMENT 'The file as text, unchanged. Null if it is not valid UTF-8',
  file_modified_at  TIMESTAMP COMMENT 'When the file was written to the volume',
  loaded_at         TIMESTAMP COMMENT 'When this row was loaded'
)
USING DELTA
COMMENT 'One row per landed EDGAR submissions or submissions history file, unparsed'
