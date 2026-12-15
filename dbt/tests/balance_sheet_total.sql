{{ config(severity='error') }}
-- Hard during the validation slice: total_assets equals liabilities_and_equity in
-- every filing that reports both. Company Facts states no precision, so values are
-- compared exactly.
with totals as (
    select
        entity_id,
        period_end,
        accession_number,
        max(case when metric = 'total_assets' then value end) as total_assets,
        max(case when metric = 'liabilities_and_equity' then value end) as liabilities_and_equity
    from {{ ref('fct_financials_history') }}
    where metric in ('total_assets', 'liabilities_and_equity')
    group by entity_id, period_end, accession_number
)

select *
from totals
where total_assets is not null
    and liabilities_and_equity is not null
    and total_assets <> liabilities_and_equity
