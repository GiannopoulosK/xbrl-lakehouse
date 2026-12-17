CREATE TABLE fct_financials_history (
    history_key text PRIMARY KEY,
    entity_id text NOT NULL REFERENCES dim_company,
    metric text NOT NULL REFERENCES dim_metric,
    period_type text,
    period_start date,
    period_end date,
    fiscal_year_label integer,
    value numeric(38,10),
    currency text,
    decimals integer,
    null_reason text,
    is_derived boolean,
    derived_from text,
    accession_number text,
    form_type text,
    is_amendment boolean,
    amends_accession text,
    filed_date date,
    filed_date_source text,
    is_primary_period boolean,
    version_seq integer,
    value_changed boolean,
    mapping_id text,
    taxonomy text,
    concept text,
    dimensions text,
    mapping_confidence text,
    mapping_version integer,
    fact_key text,
    pipeline_version integer,
    ingest_run_id text,
    source_file_path text,
    file_sha256 text,
    filing_url text
);

CREATE INDEX ON fct_financials_history (entity_id, metric, period_end);

COMMENT ON COLUMN fct_financials_history.history_key IS
    'SHA-256 of entity, metric, period and accession number (silver metric_value_key)';
COMMENT ON COLUMN fct_financials_history.entity_id IS
    'CIK, 10 digits, or LEI for an ESEF filer';
COMMENT ON COLUMN fct_financials_history.metric IS
    'Canonical metric';
COMMENT ON COLUMN fct_financials_history.period_type IS
    'duration or instant';
COMMENT ON COLUMN fct_financials_history.period_start IS
    'First day of the fiscal year; null for instants and for nulls whose period was not reported';
COMMENT ON COLUMN fct_financials_history.period_end IS
    'Last day of the fiscal year, or the balance sheet date';
COMMENT ON COLUMN fct_financials_history.fiscal_year_label IS
    'Fiscal year as the company names it, from the period end and how the company names its years (ADR 17), never from EDGAR''s fy';
COMMENT ON COLUMN fct_financials_history.value IS
    'Resolved value in full units; null when null_reason is set';
COMMENT ON COLUMN fct_financials_history.currency IS
    'ISO 4217 currency of the value';
COMMENT ON COLUMN fct_financials_history.decimals IS
    'Stated precision. Company Facts has none, so always null';
COMMENT ON COLUMN fct_financials_history.null_reason IS
    'not_reported or conflict when value is null';
COMMENT ON COLUMN fct_financials_history.is_derived IS
    'True for total_liabilities derived as liabilities_and_equity minus total_equity';
COMMENT ON COLUMN fct_financials_history.derived_from IS
    'The mapping rows a derived value was computed from';
COMMENT ON COLUMN fct_financials_history.accession_number IS
    'EDGAR accession number, or filings.xbrl.org filing ID, of the reporting filing';
COMMENT ON COLUMN fct_financials_history.form_type IS
    'Form of the reporting filing, e.g. 10-K, 10-K/A or ESEF annual report';
COMMENT ON COLUMN fct_financials_history.is_amendment IS
    'True for an amendment such as 10-K/A';
COMMENT ON COLUMN fct_financials_history.amends_accession IS
    'The filing an amendment amends, where known';
COMMENT ON COLUMN fct_financials_history.filed_date IS
    'Knowledge time, the date the filing became public';
COMMENT ON COLUMN fct_financials_history.filed_date_source IS
    'Where filed_date comes from: edgar_filing_date; for ESEF the publication date filings.xbrl.org records (xbrl_filings_published), else the date it added the filing (xbrl_filings_date_added)';
COMMENT ON COLUMN fct_financials_history.is_primary_period IS
    'True when the period is the filing''s own fiscal year; false for comparatives';
COMMENT ON COLUMN fct_financials_history.version_seq IS
    'Order of the filings for this entity, metric and period: by filing date; on the same day an amendment after its original, then by accession number';
COMMENT ON COLUMN fct_financials_history.value_changed IS
    'True when the value differs from the last earlier version that has a value. A null version, and a value after only nulls, is never a change';
COMMENT ON COLUMN fct_financials_history.mapping_id IS
    'Mapping row that produced the value';
COMMENT ON COLUMN fct_financials_history.taxonomy IS
    'Taxonomy of the source fact';
COMMENT ON COLUMN fct_financials_history.concept IS
    'Concept of the source fact';
COMMENT ON COLUMN fct_financials_history.dimensions IS
    'Axis=Member pairs of the source fact, for the few values a company-specific mapping row takes from one member (ADR 12). Null for a total';
COMMENT ON COLUMN fct_financials_history.mapping_confidence IS
    'high, medium or low';
COMMENT ON COLUMN fct_financials_history.mapping_version IS
    'Version of the metric mapping used';
COMMENT ON COLUMN fct_financials_history.fact_key IS
    'Source fact in silver.facts';
COMMENT ON COLUMN fct_financials_history.pipeline_version IS
    'Version of the Silver logic';
COMMENT ON COLUMN fct_financials_history.ingest_run_id IS
    'Downloader run that landed the source file';
COMMENT ON COLUMN fct_financials_history.source_file_path IS
    'Landed file the source fact was parsed from';
COMMENT ON COLUMN fct_financials_history.file_sha256 IS
    'SHA-256 of that file';
COMMENT ON COLUMN fct_financials_history.filing_url IS
    'EDGAR index page of the reporting filing';
