-- silver.metric_values: one resolved value per entity, metric, period and filing, or
-- an explicit null with a reason (ADR 8). Rebuilt in full by every run for its
-- pipeline_version, from silver.facts, silver.filings and silver.metric_mapping.
-- {table} is replaced with the quoted catalog.schema.table name (TableDefinition.create).
CREATE TABLE IF NOT EXISTS {table} (
  metric_value_key    STRING         NOT NULL COMMENT 'SHA-256 of entity, metric, period start, period end and accession number',
  entity_id           STRING         NOT NULL COMMENT 'CIK, 10 digits',
  canonical_metric    STRING         NOT NULL COMMENT 'e.g. revenue, total_assets',
  period_type         STRING         NOT NULL COMMENT 'duration or instant',
  period_start        DATE           COMMENT 'First day of the fiscal year. Null for instants, and for a null value whose period was not reported',
  period_end          DATE           NOT NULL COMMENT 'Last day of the fiscal year, or the balance sheet date',
  accession_number    STRING         NOT NULL COMMENT 'Filing that reported the value. Joins to silver.filings',
  value               DECIMAL(38,10) COMMENT 'Resolved value in full units, sign as the metric defines it. Null when null_reason is set',
  unit                STRING         COMMENT 'ISO 4217 currency of the value',
  null_reason         STRING         COMMENT 'Set when value is null: not_reported or conflict',
  is_derived          BOOLEAN        NOT NULL COMMENT 'True for total_liabilities derived as liabilities_and_equity minus total_equity',
  derived_from        STRING         COMMENT 'For a derived value: the mapping rows it was computed from',
  mapping_id          STRING         COMMENT 'Mapping row that produced the value. Null for derived values and nulls',
  taxonomy            STRING         COMMENT 'Taxonomy of the source fact',
  concept             STRING         COMMENT 'Concept of the source fact',
  dimensions          STRING         COMMENT 'Axis=Member pairs of the source fact. Null for a total, as nearly every value is',
  mapping_confidence  STRING         COMMENT 'high, medium or low. Derived values are medium',
  mapping_version     INT            NOT NULL COMMENT 'Version of silver.metric_mapping used',
  fact_key            STRING         COMMENT 'Source fact in silver.facts. Null for derived values and nulls',
  form_type           STRING         COMMENT 'Form of the reporting filing, e.g. 10-K or 10-K/A',
  filed_date          DATE           COMMENT 'Filing date of the reporting filing',
  source_file_path    STRING         COMMENT 'Landed file the source fact was parsed from',
  file_sha256         STRING         COMMENT 'SHA-256 of that file',
  ingest_run_id       STRING         COMMENT 'Downloader run that landed the file',
  pipeline_version    INT            NOT NULL COMMENT 'Version of the Silver logic that wrote the row'
)
USING DELTA
COMMENT 'One resolved metric value per entity, metric, period and filing, or a null with its reason'
