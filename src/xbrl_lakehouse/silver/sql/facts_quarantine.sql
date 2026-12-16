-- silver.facts_quarantine: candidate facts a hard quality rule rejected, with the
-- rule and reason (ADR 9). Rebuilt in full with silver.metric_values.
-- {table} is replaced with the quoted catalog.schema.table name (TableDefinition.create).
CREATE TABLE IF NOT EXISTS {table} (
  rule_id           STRING         NOT NULL COMMENT 'Quality rule that rejected the fact, e.g. conflicting_values',
  reason            STRING         NOT NULL COMMENT 'Why, in words',
  canonical_metric  STRING         NOT NULL COMMENT 'Metric the fact was a candidate for',
  mapping_id        STRING         NOT NULL COMMENT 'Mapping row that made it a candidate',
  fact_key          STRING         NOT NULL COMMENT 'The fact in silver.facts',
  entity_id         STRING         NOT NULL COMMENT 'CIK, 10 digits',
  taxonomy          STRING         COMMENT 'e.g. us-gaap',
  concept           STRING         COMMENT 'e.g. Revenues',
  dimensions        STRING         COMMENT 'Axis=Member pairs. Null for a fact without dimensions',
  unit              STRING         COMMENT 'e.g. USD',
  period_start      DATE           COMMENT 'Null for instants',
  period_end        DATE           COMMENT 'Last day of the period, or the date of an instant',
  accession_number  STRING         COMMENT 'Filing that reported the fact',
  value             DECIMAL(38,10) COMMENT 'Value as reported',
  form_type         STRING         COMMENT 'Form of the reporting filing',
  filed_date        DATE           COMMENT 'Filing date of the reporting filing',
  source_file_path  STRING         COMMENT 'Landed file the fact was parsed from',
  file_sha256       STRING         COMMENT 'SHA-256 of that file',
  ingest_run_id     STRING         COMMENT 'Downloader run that landed the file',
  pipeline_version  INT            NOT NULL COMMENT 'Version of the Silver logic that wrote the row'
)
USING DELTA
COMMENT 'Candidate facts rejected by a hard quality rule, with the rule and reason'
