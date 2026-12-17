{{ config(severity='warn') }}
-- Warning: an EDGAR company's latest annual report states its own fiscal year
-- (Company Facts' fy) as another year than Gold's label: the company may name
-- its years after the year they start in, which fiscal_year_named_by in
-- config/universe.toml has to say (ADR 17). Only the latest report is compared:
-- older filings, and the data sets' rows, often state fy a year off.
with labels as (
    select
        entity_id,
        accession_number,
        period_end,
        fiscal_year_label,
        dense_rank() over (
            partition by entity_id order by period_end desc, accession_number desc
        ) as recency
    from {{ ref('fct_financials_history') }}
    where is_primary_period
        and not is_amendment
        and form_type in ('10-K', '10-KT', '20-F', '40-F')
),

stated as (
    select entity_id, accession_number, period_end, max_by(fiscal_year, facts) as fiscal_year
    from (
        select entity_id, accession_number, period_end, fiscal_year, count(*) as facts
        from {{ source('silver', 'facts') }}
        where pipeline_version = {{ var('pipeline_version') }}
            and source_file_path like '%/companyfacts_%'
            and fiscal_year is not null
        group by entity_id, accession_number, period_end, fiscal_year
    )
    group by entity_id, accession_number, period_end
)

select distinct
    l.entity_id,
    l.accession_number,
    l.period_end,
    l.fiscal_year_label,
    s.fiscal_year as edgar_fiscal_year
from labels as l
inner join stated as s
    on l.entity_id = s.entity_id
    and l.accession_number = s.accession_number
    and l.period_end = s.period_end
where l.recency = 1
    and l.fiscal_year_label <> s.fiscal_year
