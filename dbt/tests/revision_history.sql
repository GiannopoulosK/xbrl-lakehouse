-- Validation criterion 4, the filing-history acceptance test (ADR 10). GoPro filed
-- its FY2025 10-K on 2026-03-12 and a 10-K/A on 2026-10-19. For every metric of
-- that year the history keeps both, the 10-K first; the latest value is the
-- amendment's and the original the 10-K's; as of a date between the two filings
-- the value is the 10-K's, and from the amendment's filing date the 10-K/A's.
-- A metric without both versions fails too, so the test cannot pass on no data.
{% set gopro = '0001500435' %}
{% set ten_k = '0001500435-26-000006' %}
{% set amendment = '0001500435-26-000068' %}

with history as (
    select
        metric,
        count(*) as versions,
        min_by(accession_number, version_seq) as first_version,
        max_by(accession_number, version_seq) as last_version
    from {{ ref('fct_financials_history') }}
    where entity_id = '{{ gopro }}' and fiscal_year_label = 2025
    group by metric
),

latest as (
    select metric, accession_number
    from {{ ref('fct_financials') }}
    where entity_id = '{{ gopro }}' and fiscal_year_label = 2025
),

original as (
    select metric, accession_number
    from {{ ref('fct_financials_original') }}
    where entity_id = '{{ gopro }}' and fiscal_year_label = 2025
),

between_filings as (
    select metric, accession_number
    from ({{ financials_as_of(ref('fct_financials_history'), "date'2026-06-30'") }})
    where entity_id = '{{ gopro }}' and fiscal_year_label = 2025
),

amendment_day as (
    select metric, accession_number
    from ({{ financials_as_of(ref('fct_financials_history'), "date'2026-10-19'") }})
    where entity_id = '{{ gopro }}' and fiscal_year_label = 2025
)

select
    m.metric,
    h.versions,
    h.first_version,
    h.last_version,
    l.accession_number as latest,
    o.accession_number as original,
    b.accession_number as as_of_2026_06_30,
    a.accession_number as as_of_2026_10_19
from {{ ref('dim_metric') }} as m
left join history as h on m.metric = h.metric
left join latest as l on m.metric = l.metric
left join original as o on m.metric = o.metric
left join between_filings as b on m.metric = b.metric
left join amendment_day as a on m.metric = a.metric
where not coalesce(
    h.versions = 2
    and h.first_version = '{{ ten_k }}'
    and h.last_version = '{{ amendment }}'
    and l.accession_number = '{{ amendment }}'
    and o.accession_number = '{{ ten_k }}'
    and b.accession_number = '{{ ten_k }}'
    and a.accession_number = '{{ amendment }}',
    false
)
