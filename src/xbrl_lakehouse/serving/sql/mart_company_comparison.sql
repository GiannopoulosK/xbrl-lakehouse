CREATE TABLE mart_company_comparison (
    financial_key text PRIMARY KEY REFERENCES fct_financials,
    entity_id text NOT NULL REFERENCES dim_company,
    metric text NOT NULL REFERENCES dim_metric,
    fiscal_year_label integer,
    period_type text,
    period_start date,
    period_end date,
    value numeric(38,10),
    currency text,
    null_reason text,
    is_revised boolean,
    eur_rate numeric(20,8),
    rate_basis text,
    accession_number text,
    filed_date date,
    filing_url text
);

COMMENT ON COLUMN mart_company_comparison.financial_key IS
    'entity_id, metric and period_end, as in fct_financials';
COMMENT ON COLUMN mart_company_comparison.entity_id IS
    'CIK, 10 digits, or LEI for an ESEF filer';
COMMENT ON COLUMN mart_company_comparison.metric IS
    'Canonical metric';
COMMENT ON COLUMN mart_company_comparison.fiscal_year_label IS
    'Fiscal year as the company names it (ADR 17)';
COMMENT ON COLUMN mart_company_comparison.period_type IS
    'duration (income statement) or instant (balance sheet)';
COMMENT ON COLUMN mart_company_comparison.period_start IS
    'First day of the fiscal year; null for instants';
COMMENT ON COLUMN mart_company_comparison.period_end IS
    'Last day of the fiscal year, or the balance sheet date';
COMMENT ON COLUMN mart_company_comparison.value IS
    'Latest value in full units of the reporting currency; null when null_reason is set';
COMMENT ON COLUMN mart_company_comparison.currency IS
    'ISO 4217 reporting currency of the value (silver unit)';
COMMENT ON COLUMN mart_company_comparison.null_reason IS
    'not_reported or conflict when value is null';
COMMENT ON COLUMN mart_company_comparison.is_revised IS
    'True when the latest value differs from the original';
COMMENT ON COLUMN mart_company_comparison.eur_rate IS
    'Units of the reporting currency per 1 EUR, as the ECB quotes them: the closing rate, or the average of the daily rates over the fiscal year. 1 for a value in EUR. Null when no ECB rate covers the period';
COMMENT ON COLUMN mart_company_comparison.rate_basis IS
    'closing (instant), average (duration), or none (a value in EUR). Null without a rate';
COMMENT ON COLUMN mart_company_comparison.accession_number IS
    'Filing of the latest value';
COMMENT ON COLUMN mart_company_comparison.filed_date IS
    'Date that filing became public';
COMMENT ON COLUMN mart_company_comparison.filing_url IS
    'Where to read that filing';
