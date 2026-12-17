CREATE TABLE fct_financials_original (
    entity_id text NOT NULL REFERENCES dim_company,
    metric text NOT NULL REFERENCES dim_metric,
    period_end date NOT NULL,
    value numeric(38,10),
    filed_date date NOT NULL,
    PRIMARY KEY (entity_id, metric, period_end)
);

COMMENT ON COLUMN fct_financials_original.entity_id IS
    'CIK, 10 digits, or LEI for an ESEF filer';
COMMENT ON COLUMN fct_financials_original.metric IS
    'Canonical metric';
COMMENT ON COLUMN fct_financials_original.period_end IS
    'Last day of the fiscal year, or the balance sheet date';
COMMENT ON COLUMN fct_financials_original.value IS
    'Resolved value in full units; null when null_reason is set';
COMMENT ON COLUMN fct_financials_original.filed_date IS
    'Knowledge time, the date the filing became public';
