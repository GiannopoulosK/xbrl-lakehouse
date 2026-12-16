-- bronze.ecb_exr: one row per landed ECB reference rates file, a calendar year (ADR 5, 15).
-- Append only, from Auto Loader. Only columns Spark always fills are NOT NULL:
-- nothing in a file may stop the load.
-- {table} is replaced with the quoted catalog.schema.table name (TableDefinition.create).
CREATE TABLE IF NOT EXISTS {table} (
  file_path         STRING    NOT NULL COMMENT 'Landed file, as the volume path the downloader records. Joins to ops.ingest_manifest.path',
  dataset           STRING    COMMENT 'exr, from the file name. Null if the path is outside the landing layout',
  entity_id         STRING    COMMENT 'all: the rates are not about one entity',
  ingest_date       DATE      COMMENT 'Download date, from the path',
  ingest_run_id     STRING    COMMENT 'Downloader run, from the path',
  size_bytes        BIGINT    COMMENT 'File size',
  sha256            STRING    NOT NULL COMMENT 'SHA-256 of the exact landed bytes',
  content           STRING    COMMENT 'The file as text, unchanged. Null if it is not valid UTF-8',
  file_modified_at  TIMESTAMP COMMENT 'When the file was written to the volume',
  loaded_at         TIMESTAMP COMMENT 'When this row was loaded'
)
USING DELTA
COMMENT 'One row per landed ECB euro reference rates file (one calendar year, every currency), unparsed CSV'
