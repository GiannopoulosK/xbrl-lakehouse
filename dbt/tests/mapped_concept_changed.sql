{{ config(severity='warn') }}
-- Warning: the concept behind a company's values changed from one fiscal year to
-- the next, as each year's own annual report first gave it: a comparability risk
-- for the coverage report. Read from the original figures, because the latest
-- value of most years is a comparative from the next report (not primary).
with originals as (
    select
        entity_id,
        metric,
        fiscal_year_label,
        concept,
        lag(concept) over (
            partition by entity_id, metric order by fiscal_year_label
        ) as previous_concept
    from {{ ref('fct_financials_original') }}
    where concept is not null
)

select *
from originals
where previous_concept is not null and concept <> previous_concept
