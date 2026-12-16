-- bronze.edgar_fsds: the Financial Statement Data Sets rows of the companies the
-- pipeline ingests (ADR 12). Each landed quarter ZIP is read once; its rows are
-- kept unchanged, one row per line, with each file's header line.
-- {table} is replaced with the quoted catalog.schema.table name (TableDefinition.create).
CREATE TABLE IF NOT EXISTS {table} (
  file_path      STRING    NOT NULL COMMENT 'Landed quarter ZIP, as the volume path the downloader records. Joins to ops.ingest_manifest.path',
  quarter        STRING    COMMENT 'Data sets quarter, e.g. 2025q1, from the file name',
  ingest_date    DATE      COMMENT 'Download date, from the path',
  ingest_run_id  STRING    COMMENT 'Downloader run, from the path',
  sha256         STRING    NOT NULL COMMENT 'SHA-256 of the landed ZIP',
  member         STRING    NOT NULL COMMENT 'File in the ZIP: sub.txt, num.txt, pre.txt or tag.txt',
  line_number    INT       NOT NULL COMMENT 'Line in that file; 1 is the tab-separated header',
  line           STRING    COMMENT 'The line, unchanged, without its line break. Null if it is not valid UTF-8',
  loaded_at      TIMESTAMP COMMENT 'When this row was loaded'
)
USING DELTA
COMMENT 'Financial Statement Data Sets lines of the ingested companies, one row per line'
