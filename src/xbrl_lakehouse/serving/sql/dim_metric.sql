CREATE TABLE dim_metric (
    metric text PRIMARY KEY,
    definition text,
    period_type text,
    role text NOT NULL
);

COMMENT ON COLUMN dim_metric.metric IS
    'Metric name, e.g. revenue';
COMMENT ON COLUMN dim_metric.definition IS
    'What the metric measures';
COMMENT ON COLUMN dim_metric.period_type IS
    'duration (income statement) or instant (balance sheet)';
COMMENT ON COLUMN dim_metric.role IS
    'core, supporting (used for checks and derivation) or validation only';
