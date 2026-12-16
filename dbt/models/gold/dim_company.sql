{#
  One row per company. The reporting standard is the taxonomy its metric values
  come from: us-gaap or ifrs-full (not ext, a filer's own concepts).
#}
with standards as (
    select entity_id, max_by(taxonomy, facts) as reporting_standard
    from (
        select entity_id, taxonomy, count(*) as facts
        from {{ source('silver', 'metric_values') }}
        where pipeline_version = {{ var('pipeline_version') }}
            and taxonomy in ('us-gaap', 'ifrs-full')
        group by entity_id, taxonomy
    )
    group by entity_id
)

select
    e.entity_id,
    e.name,
    try_element_at(e.tickers, 1) as ticker,
    e.fiscal_year_end,
    e.country,
    e.sic,
    e.sic_description,
    e.filer_category,
    e.lei,
    s.reporting_standard
from {{ source('silver', 'entities') }} as e
left join standards as s on e.entity_id = s.entity_id
where e.pipeline_version = {{ var('pipeline_version') }}
