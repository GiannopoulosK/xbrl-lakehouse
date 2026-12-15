{{ config(materialized='view') }}
{#
  The latest value for each entity, metric and period: the highest version_seq,
  except that a null never replaces a value (an amendment that reports nothing
  for a metric leaves the earlier version latest). With the originally reported
  value alongside.
#}
with ranked as (
    select
        *,
        row_number() over (
            partition by entity_id, metric, period_end
            order by value is not null desc, version_seq desc
        ) as latest_rank,
        count(*) over (partition by entity_id, metric, period_end) as version_count
    from {{ ref('fct_financials_history') }}
)

select
    concat_ws('|', r.entity_id, r.metric, cast(r.period_end as string)) as financial_key,
    r.* except (latest_rank),
    o.value as original_value,
    o.accession_number as original_accession_number,
    coalesce(o.value is not null and not (r.value <=> o.value), false) as is_revised
from ranked as r
left join {{ ref('fct_financials_original') }} as o
    on r.entity_id = o.entity_id
    and r.metric = o.metric
    and r.period_end = o.period_end
where r.latest_rank = 1
