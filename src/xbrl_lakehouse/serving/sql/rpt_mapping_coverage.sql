CREATE TABLE rpt_mapping_coverage (
    entity_id text NOT NULL REFERENCES dim_company,
    metric text NOT NULL REFERENCES dim_metric,
    fiscal_year_label integer,
    period_end date,
    coverage_status text,
    null_reason text,
    filled_later boolean,
    concept text,
    concept_changed boolean,
    mapping_confidence text,
    filing_url text
);

COMMENT ON COLUMN rpt_mapping_coverage.entity_id IS
    'CIK, 10 digits, or LEI for an ESEF filer';
COMMENT ON COLUMN rpt_mapping_coverage.metric IS
    'Canonical metric';
COMMENT ON COLUMN rpt_mapping_coverage.fiscal_year_label IS
    'Fiscal year, e.g. 2025';
COMMENT ON COLUMN rpt_mapping_coverage.period_end IS
    'Last day of the fiscal year';
COMMENT ON COLUMN rpt_mapping_coverage.coverage_status IS
    'reported (from a mapped concept), derived, null (see null_reason), or missing: no value and no reason, which validation criterion 1 forbids';
COMMENT ON COLUMN rpt_mapping_coverage.null_reason IS
    'not_reported or conflict, for a null';
COMMENT ON COLUMN rpt_mapping_coverage.filled_later IS
    'True when the year''s own report gave no value but a later filing did, as a comparative or an amendment';
COMMENT ON COLUMN rpt_mapping_coverage.concept IS
    'Concept chosen by the mapping''s priority order';
COMMENT ON COLUMN rpt_mapping_coverage.concept_changed IS
    'True when concept or dimensions differ from the previous ones, a comparability risk';
COMMENT ON COLUMN rpt_mapping_coverage.mapping_confidence IS
    'high, medium or low';
COMMENT ON COLUMN rpt_mapping_coverage.filing_url IS
    'Its EDGAR index page';
