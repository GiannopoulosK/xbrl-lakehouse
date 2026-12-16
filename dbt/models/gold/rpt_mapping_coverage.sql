{#
  The mapping coverage report: for each company, fiscal year and metric, how
  that year's own annual report gave the value. The concept chosen and its
  confidence, a derived value, or the reason for a null; and whether the
  concept differs from the one the company's previous report used. A year its
  own report left null may have a value from a later filing (a comparative or
  an amendment): filled_later says so, with the latest value alongside.

  A fiscal year is covered when its own report gave anything (Silver then
  expects every metric of it, ADR 8). A metric with no row at all in such a
  year is `missing`, which validation criterion 1 does not allow.
#}
with original as (
    select *
    from {{ ref('fct_financials_original') }}
),

years as (
    select distinct entity_id, fiscal_year_label, period_end
    from original
),

grid as (
    select y.entity_id, y.fiscal_year_label, y.period_end, m.metric, m.role
    from years as y
    cross join {{ ref('dim_metric') }} as m
),

coverage as (
    select
        g.*,
        o.value,
        o.currency,
        o.null_reason,
        o.is_derived,
        o.derived_from,
        o.taxonomy,
        o.concept,
        o.mapping_id,
        o.mapping_confidence,
        o.mapping_version,
        o.accession_number,
        o.form_type,
        o.filed_date,
        o.filing_url,
        -- The concept of the last earlier year that had one: a null year
        -- neither changes nor resets it.
        last(o.concept, true) over (
            partition by g.entity_id, g.metric
            order by g.period_end
            rows between unbounded preceding and 1 preceding
        ) as previous_concept
    from grid as g
    left join original as o
        on g.entity_id = o.entity_id
        and g.metric = o.metric
        and g.period_end = o.period_end
)

select
    c.entity_id,
    d.name as company_name,
    c.fiscal_year_label,
    c.period_end,
    c.metric,
    c.role as metric_role,
    case
        when c.value is not null and c.is_derived then 'derived'
        when c.value is not null then 'reported'
        when c.null_reason is not null then 'null'
        else 'missing'
    end as coverage_status,
    c.null_reason,
    c.taxonomy,
    c.concept,
    c.previous_concept,
    coalesce(c.concept <> c.previous_concept, false) as concept_changed,
    c.mapping_confidence,
    c.mapping_id,
    c.derived_from,
    c.value,
    c.currency,
    c.mapping_version,
    coalesce(c.value is null and l.value is not null, false) as filled_later,
    l.value as latest_value,
    l.accession_number as latest_accession_number,
    c.accession_number,
    c.form_type,
    c.filed_date,
    c.filing_url
from coverage as c
left join {{ ref('dim_company') }} as d on c.entity_id = d.entity_id
left join {{ ref('fct_financials') }} as l
    on c.entity_id = l.entity_id
    and c.metric = l.metric
    and c.period_end = l.period_end
