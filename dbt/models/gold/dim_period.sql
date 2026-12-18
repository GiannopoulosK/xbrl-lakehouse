{#
  One row per company and fiscal year: the label and the calendar dates. Of two
  years with one label, after a change of fiscal year end, the later (ADR 24).
#}
with years as (
    select entity_id, fiscal_year_label, period_start, period_end
    from {{ ref('fct_financials_history') }}
    where period_type = 'duration' and period_start is not null
    qualify period_end = max(period_end) over (partition by entity_id, fiscal_year_label)
)

select
    entity_id,
    fiscal_year_label,
    concat('FY', fiscal_year_label) as fiscal_period,
    min(period_start) as period_start,
    max(period_end) as period_end
from years
group by entity_id, fiscal_year_label
