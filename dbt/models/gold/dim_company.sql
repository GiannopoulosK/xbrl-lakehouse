{#
  One row per company. The reporting standard is the taxonomy its metric values
  come from: us-gaap or ifrs-full (not ext, a filer's own concepts).

  The display name, ticker and country come from the companies seed (the
  universe): EDGAR's names are in capitals and it lists no ticker for some
  companies, and ESEF reports state neither ticker nor country. A company that
  has left the universe but is still in Silver falls back to what it filed.
#}
with standards as (
    select entity_id, max_by(taxonomy, facts) as reporting_standard
    from (
        select entity_id, taxonomy, count(*) as facts
        from {{ ref('stg_metric_values') }}
        where taxonomy in ('us-gaap', 'ifrs-full')
        group by entity_id, taxonomy
    )
    group by entity_id
)

select
    e.entity_id,
    coalesce(c.name, e.name) as name,
    e.name as filer_name,
    coalesce(c.ticker, try_element_at(e.tickers, 1)) as ticker,
    e.fiscal_year_end,
    coalesce(c.country, e.country) as country,
    e.sic,
    e.sic_description,
    e.filer_category,
    e.lei,
    s.reporting_standard
from {{ ref('stg_entities') }} as e
left join {{ ref('companies') }} as c on e.entity_id = c.entity_id
left join standards as s on e.entity_id = s.entity_id
