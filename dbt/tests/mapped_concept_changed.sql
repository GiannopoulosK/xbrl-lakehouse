{{ config(severity='warn') }}
-- Warning: the concept behind a company's latest values changed from one fiscal
-- year to the next: a comparability risk for the coverage report.
with latest as (
    select
        entity_id,
        metric,
        fiscal_year_label,
        concept,
        lag(concept) over (
            partition by entity_id, metric order by fiscal_year_label
        ) as previous_concept
    from {{ ref('fct_financials') }}
    where concept is not null and is_primary_period
)

select *
from latest
where previous_concept is not null and concept <> previous_concept
