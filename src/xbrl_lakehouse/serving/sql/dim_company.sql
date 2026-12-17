CREATE TABLE dim_company (
    entity_id text PRIMARY KEY,
    -- Sorted by bytes, as Databricks does, whatever the database's language.
    name text COLLATE "C" NOT NULL,
    filer_name text,
    ticker text,
    country text,
    reporting_standard text,
    fiscal_year_end text,
    sic_description text
);

COMMENT ON COLUMN dim_company.entity_id IS
    'CIK, 10 digits, or LEI for an ESEF filer';
COMMENT ON COLUMN dim_company.name IS
    'Display name, from the universe (companies seed); the filer''s own name for a company no longer in it';
COMMENT ON COLUMN dim_company.filer_name IS
    'Company name as the filer states it (EDGAR submissions or the ESEF index)';
COMMENT ON COLUMN dim_company.ticker IS
    'Main ticker, from the universe (companies seed); else the first one EDGAR lists';
COMMENT ON COLUMN dim_company.country IS
    'Country of the company, ISO 3166 alpha-2, from the universe (companies seed)';
COMMENT ON COLUMN dim_company.reporting_standard IS
    'us-gaap or ifrs-full, from the taxonomy of the company''s metric values';
COMMENT ON COLUMN dim_company.fiscal_year_end IS
    'Fiscal year end as MMDD';
COMMENT ON COLUMN dim_company.sic_description IS
    'Its description';
