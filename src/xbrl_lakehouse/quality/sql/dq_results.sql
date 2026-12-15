-- ops.dq_results: one row per quality rule per run (ADR 9). Appended by the Bronze task,
-- the Silver metrics task and dbt (Gold tests); never updated.
-- {table} is replaced with the quoted catalog.schema.table name (TableDefinition.create).
CREATE TABLE IF NOT EXISTS {table} (
  run_id            STRING    NOT NULL COMMENT 'Job run ID, or the dbt invocation ID',
  rule_id           STRING    NOT NULL COMMENT 'Name of the rule or dbt test',
  layer             STRING    NOT NULL COMMENT 'bronze, silver or gold',
  severity          STRING    NOT NULL COMMENT 'hard (quarantine or fail) or warning (flag)',
  table_name        STRING    COMMENT 'Table the rule checked',
  failed_count      BIGINT    NOT NULL COMMENT 'Rows that failed the rule',
  checked_count     BIGINT    COMMENT 'Rows the rule checked, where known',
  description       STRING    COMMENT 'What the rule checks',
  pipeline_version  INT       COMMENT 'Version of the Silver logic, for Silver rules',
  checked_at        TIMESTAMP NOT NULL COMMENT 'When the rule ran (UTC)'
)
USING DELTA
COMMENT 'Quality rule outcomes, one row per rule per run'
