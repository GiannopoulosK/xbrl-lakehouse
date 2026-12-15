{#
  One row per company and fiscal year: the label and the calendar dates.
#}
select
    entity_id,
    fiscal_year_label,
    concat('FY', fiscal_year_label) as fiscal_period,
    min(period_start) as period_start,
    max(period_end) as period_end
from {{ ref('fct_financials_history') }}
where period_type = 'duration' and period_start is not null
group by entity_id, fiscal_year_label
