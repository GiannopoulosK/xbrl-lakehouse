{{ config(severity='warn') }}
-- Warning: total_assets = total_liabilities + total_equity, only where liabilities
-- are reported, not derived (a derived value satisfies it by construction).
with parts as (
    select
        entity_id,
        period_end,
        accession_number,
        max(case when metric = 'total_assets' then value end) as total_assets,
        max(case when metric = 'total_liabilities' and not is_derived then value end) as total_liabilities,
        max(case when metric = 'total_equity' then value end) as total_equity
    from {{ ref('fct_financials_history') }}
    group by entity_id, period_end, accession_number
)

select *, total_assets - total_liabilities - total_equity as difference
from parts
where total_assets is not null
    and total_liabilities is not null
    and total_equity is not null
    and total_assets <> total_liabilities + total_equity
