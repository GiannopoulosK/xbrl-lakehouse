{{ config(severity='error') }}
-- Hard: a total equity that cannot be right, usually another figure under the
-- equity concept (ADR 9). Either of:
-- 1. Within one filing, reported assets differ from liabilities plus equity by
--    more than 10% of assets, after temporary equity (redeemable shares and
--    interests, which sit between the two). Smaller differences are the warning
--    accounting_equation.
-- 2. For one date, the latest and the original value are so far apart that one is
--    below a quarter of the other, by more than 5% of assets. Aflac's FY2021
--    restatement for a new insurance standard, to 51%, is real and passes.
-- A real case that fails is checked against the filings and excluded here.
with parts as (
    select
        entity_id,
        period_end,
        accession_number,
        max(case when metric = 'total_assets' then value end) as assets,
        max(case when metric = 'total_liabilities' and not is_derived then value end) as liabilities,
        max(case when metric = 'total_equity' then value end) as equity
    from {{ ref('fct_financials_history') }}
    group by entity_id, period_end, accession_number
),

temporary as (
    select entity_id, period_end, accession_number, max(value) as temporary_equity
    from {{ ref('stg_facts') }}
    where taxonomy = 'us-gaap'
        and dimensions is null
        and concept in (
            'TemporaryEquityCarryingAmountAttributableToParent',
            'TemporaryEquityCarryingAmountIncludingPortionAttributableToNoncontrollingInterests',
            'RedeemableNoncontrollingInterestEquityCarryingAmount'
        )
    group by entity_id, period_end, accession_number
),

latest as (
    select
        entity_id,
        period_end,
        max(case when metric = 'total_assets' then value end) as assets,
        max(case when metric = 'total_equity' then value end) as equity,
        max(case when metric = 'total_equity' then original_value end) as original_equity,
        max(case when metric = 'total_equity' then accession_number end) as accession_number
    from {{ ref('fct_financials') }}
    group by entity_id, period_end
)

select
    p.entity_id,
    p.period_end,
    p.accession_number,
    'balance' as failed_check,
    p.equity,
    p.assets - p.liabilities - coalesce(t.temporary_equity, 0) as expected_equity
from parts as p
left join temporary as t
    on p.entity_id = t.entity_id
    and p.period_end = t.period_end
    and p.accession_number = t.accession_number
where abs(p.assets - p.liabilities - p.equity - coalesce(t.temporary_equity, 0)) > 0.1 * p.assets

union all

select
    entity_id,
    period_end,
    accession_number,
    'revision' as failed_check,
    equity,
    original_equity as expected_equity
from latest
where greatest(equity, original_equity) > 0
    and least(equity, original_equity) < 0.25 * greatest(equity, original_equity)
    and abs(equity - original_equity) > 0.05 * assets
