{{ config(materialized='view') }}
{#
  The figure as first reported for its own period: for each entity, metric and
  period, the earliest filing whose own fiscal year it is.
#}
select * except (original_rank)
from (
    select
        *,
        row_number() over (
            partition by entity_id, metric, period_end
            order by version_seq
        ) as original_rank
    from {{ ref('fct_financials_history') }}
    where is_primary_period
)
where original_rank = 1
