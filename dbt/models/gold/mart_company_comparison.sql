{#
  Companies side by side (ADR 15): one row per company, metric and fiscal year,
  the latest value in the reporting currency and in EUR, with the rate used.

  A balance sheet value (instant) is converted at the closing rate: the ECB
  reference rate of its period end, or of the last working day before it, up to
  7 days back. An income statement value (duration) is converted at the average
  of the daily rates over its fiscal year, if they cover the year (the first
  and last rates within 7 days of its start and end). The ECB quotes units of
  the currency per euro, so the EUR value is the value divided by the rate. A
  value in EUR is not converted. Without a rate, the EUR value is null.

  A company that changes its fiscal year end can close two years with one label
  (Archer Daniels Midland: June and December 2012). Only the later one is
  compared, for every metric; fct_financials keeps both (ADR 24). Ends up to 7
  days apart are one year with two dates (Ciena tags its 52- or 53-week year
  both on the Saturday and on 31 October): each metric takes its latest date.
#}
with rates as (
    select currency, rate_date, rate
    from {{ ref('stg_exchange_rates') }}
),

in_year as (
    select
        *,
        max(period_end) over (partition by entity_id, fiscal_year_label) as year_end
    from {{ ref('fct_financials') }}
),

financials as (
    select
        financial_key,
        entity_id,
        metric,
        period_type,
        period_start,
        period_end,
        fiscal_year_label,
        value,
        currency,
        null_reason,
        is_revised,
        accession_number,
        filed_date,
        filing_url
    from in_year
    where period_end >= date_sub(year_end, 7)
    qualify row_number() over (
        partition by entity_id, metric, fiscal_year_label order by period_end desc
    ) = 1
),

closing as (
    select
        f.financial_key,
        max_by(r.rate, r.rate_date) as rate,
        max(r.rate_date) as rate_date,
        1 as rate_count
    from financials as f
    inner join rates as r
        on r.currency = f.currency
        and r.rate_date between date_sub(f.period_end, 7) and f.period_end
    where f.period_type = 'instant'
    group by f.financial_key
),

average as (
    select
        f.financial_key,
        cast(avg(r.rate) as decimal(20, 8)) as rate,
        max(r.rate_date) as rate_date,
        count(*) as rate_count
    from financials as f
    inner join rates as r
        on r.currency = f.currency
        and r.rate_date between f.period_start and f.period_end
    where f.period_type = 'duration'
    group by f.financial_key, f.period_start, f.period_end
    having min(r.rate_date) <= date_add(f.period_start, 7)
        and max(r.rate_date) >= date_sub(f.period_end, 7)
),

converted as (
    select
        f.*,
        case
            when f.currency = 'EUR' then 'none'
            when f.period_type = 'instant' then 'closing'
            else 'average'
        end as rate_basis,
        case
            when f.currency = 'EUR' then cast(1 as decimal(20, 8))
            else coalesce(c.rate, a.rate)
        end as eur_rate,
        coalesce(c.rate_date, a.rate_date) as rate_date,
        coalesce(c.rate_count, a.rate_count) as rate_count
    from financials as f
    left join closing as c on f.financial_key = c.financial_key
    left join average as a on f.financial_key = a.financial_key
)

select
    v.financial_key,
    v.entity_id,
    d.name as company_name,
    d.ticker,
    v.metric,
    v.fiscal_year_label,
    concat('FY', v.fiscal_year_label) as fiscal_period,
    v.period_type,
    v.period_start,
    v.period_end,
    v.value,
    v.currency,
    v.null_reason,
    cast(v.value / v.eur_rate as decimal(38, 2)) as eur_value,
    v.eur_rate,
    case when v.eur_rate is not null then v.rate_basis end as rate_basis,
    v.rate_date,
    v.rate_count,
    v.is_revised,
    v.accession_number,
    v.filed_date,
    v.filing_url
from converted as v
left join {{ ref('dim_company') }} as d on v.entity_id = d.entity_id
