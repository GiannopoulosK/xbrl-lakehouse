CREATE TABLE fct_financials (
    financial_key text PRIMARY KEY,
    history_key text NOT NULL REFERENCES fct_financials_history,
    entity_id text NOT NULL REFERENCES dim_company
);

CREATE INDEX ON fct_financials (entity_id);

COMMENT ON COLUMN fct_financials.financial_key IS
    'entity_id, metric and period_end';
COMMENT ON COLUMN fct_financials.history_key IS
    'SHA-256 of entity, metric, period and accession number (silver metric_value_key)';
COMMENT ON COLUMN fct_financials.entity_id IS
    'CIK, 10 digits, or LEI for an ESEF filer';
