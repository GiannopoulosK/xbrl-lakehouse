-- silver.metric_mapping: the concept-to-metric mapping, one row per mapping row and
-- version (ADR 8). Loaded from silver/mapping/metric_mapping.csv; each run replaces
-- the rows of the CSV's version, so earlier versions stay for comparison.
-- {table} is replaced with the quoted catalog.schema.table name (TableDefinition.create).
CREATE TABLE IF NOT EXISTS {table} (
  mapping_id          STRING  NOT NULL COMMENT 'Stable key: metric:taxonomy:concept[:entity[:dimensions]]. Stored on every resolved value',
  taxonomy            STRING  NOT NULL COMMENT 'us-gaap, ifrs-full, or ext for an extension concept',
  concept             STRING  NOT NULL COMMENT 'Concept name, e.g. RevenueFromContractWithCustomerExcludingAssessedTax',
  dimensions          STRING  COMMENT 'Null: facts without dimensions only. Else the one Axis=Member set it takes, company-specific and low confidence (ADR 12)',
  canonical_metric    STRING  NOT NULL COMMENT 'Metric the concept maps to, e.g. revenue',
  entity_scope        STRING  COMMENT 'Null for every entity; a CIK for a company-specific row',
  period_type         STRING  NOT NULL COMMENT 'instant or duration. A fact of the other type is rejected',
  unit_type           STRING  NOT NULL COMMENT 'monetary for every MVP metric',
  sign_multiplier     INT     NOT NULL COMMENT '+1 or -1, for concepts whose sign convention differs from the metric',
  priority            INT     NOT NULL COMMENT '1 is preferred: the lowest number present in a filing wins',
  mapping_confidence  STRING  NOT NULL COMMENT 'high, medium or low',
  mapping_rationale   STRING  NOT NULL COMMENT 'Why the concept maps to the metric',
  valid_from_year     INT     COMMENT 'First calendar year of period end the row applies to. Null: no limit',
  valid_to_year       INT     COMMENT 'Last calendar year of period end the row applies to. Null: no limit',
  mapping_version     INT     NOT NULL COMMENT 'Version of the mapping, increased on any change'
)
USING DELTA
COMMENT 'Concept-to-metric mapping, one row per mapping row and version'
