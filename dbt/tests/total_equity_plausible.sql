{{ config(severity='error') }}
-- Hard: a total equity that cannot be right, usually another figure under the
-- equity concept (ADR 9). Either of:
-- 1. Within one filing, reported assets differ from liabilities plus equity by
--    more than 10% of assets, after temporary equity (redeemable shares and
--    interests, which sit between the two) and, where equity is the parent's
--    share only, after non-controlling interests (Bloom Energy before its IPO).
--    Smaller differences are the warning accounting_equation.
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
        max(case when metric = 'total_equity' then value end) as equity,
        max(case when metric = 'total_equity' then concept end) as equity_concept
    from {{ ref('fct_financials_history') }}
    group by entity_id, period_end, accession_number
),

-- The total of temporary equity, or its two parts; and non-controlling interests.
temporary as (
    select
        entity_id,
        period_end,
        accession_number,
        coalesce(
            max(case when concept = 'TemporaryEquityCarryingAmountIncludingPortionAttributableToNoncontrollingInterests' then value end),
            coalesce(max(case when concept = 'TemporaryEquityCarryingAmountAttributableToParent' then value end), 0)
            + coalesce(max(case when concept = 'RedeemableNoncontrollingInterestEquityCarryingAmount' then value end), 0)
        ) as temporary_equity,
        max(case when concept = 'MinorityInterest' then value end) as noncontrolling_interest
    from {{ ref('stg_facts') }}
    where taxonomy = 'us-gaap'
        and dimensions is null
        and concept in (
            'TemporaryEquityCarryingAmountAttributableToParent',
            'TemporaryEquityCarryingAmountIncludingPortionAttributableToNoncontrollingInterests',
            'RedeemableNoncontrollingInterestEquityCarryingAmount',
            'MinorityInterest'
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
),

balance as (
    select
        p.*,
        coalesce(t.temporary_equity, 0)
        + case
            when p.equity_concept = 'StockholdersEquity' then coalesce(t.noncontrolling_interest, 0)
            else 0
        end as held_apart
    from parts as p
    left join temporary as t
        on p.entity_id = t.entity_id
        and p.period_end = t.period_end
        and p.accession_number = t.accession_number
)

select
    entity_id,
    period_end,
    accession_number,
    'balance' as failed_check,
    equity,
    assets - liabilities - held_apart as expected_equity
from balance
where abs(assets - liabilities - equity - held_apart) > 0.1 * assets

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
