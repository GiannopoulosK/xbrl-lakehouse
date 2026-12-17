{#
  One row per entity, metric, fiscal period and filing that reported a value
  for it (or an explicit null). Every filing's version is kept: version_seq
  orders them by knowledge time (ADR 10).

  An annual period is identified by its end date: Silver keeps only fiscal-year
  durations and year-end balance sheet dates.
#}
with metric_values as (
    select *
    from {{ source('silver', 'metric_values') }}
    where pipeline_version = {{ var('pipeline_version') }}
),

filings as (
    select
        entity_id,
        accession_number,
        is_amendment,
        amends_accession,
        filed_date,
        filed_date_source,
        report_date,
        filing_url
    from {{ source('silver', 'filings') }}
    where pipeline_version = {{ var('pipeline_version') }}
),

naming as (
    select entity_id, named_by
    from {{ ref('fiscal_year_naming') }}
),

joined as (
    select
        v.*,
        coalesce(n.named_by, 'end') as year_named_by,
        coalesce(f.filed_date, v.filed_date) as known_date,
        -- A value whose filing silver.filings lacks: EDGAR's date, from the fact.
        coalesce(
            f.filed_date_source,
            case when v.form_type <> 'ESEF annual report' then 'edgar_filing_date' end
        ) as known_date_source,
        coalesce(f.is_amendment, v.form_type like '%/A') as amendment,
        f.amends_accession,
        f.report_date,
        f.filing_url
    from metric_values as v
    left join filings as f
        on v.entity_id = f.entity_id
        and v.accession_number = f.accession_number
    left join naming as n
        on v.entity_id = n.entity_id
),

versioned as (
    select
        *,
        -- Knowledge time; on the same day an amendment comes after its original,
        -- otherwise the higher accession number wins (spec rule 4).
        row_number() over (
            partition by entity_id, canonical_metric, period_end
            order by known_date, amendment, accession_number, metric_value_key
        ) as version_seq,
        -- The last earlier version that has a value: a null (not reported, or a
        -- conflict) is not a value, so it neither changes nor resets the value.
        last(value, true) over (
            partition by entity_id, canonical_metric, period_end
            order by known_date, amendment, accession_number, metric_value_key
            rows between unbounded preceding and 1 preceding
        ) as previous_value
    from joined
)

select
    metric_value_key as history_key,
    entity_id,
    canonical_metric as metric,
    period_type,
    period_start,
    period_end,
    {{ fiscal_year_label('period_end', 'year_named_by') }} as fiscal_year_label,
    value,
    unit as currency,
    -- Company Facts states no precision; values are compared exactly.
    cast(null as int) as decimals,
    null_reason,
    is_derived,
    derived_from,
    accession_number,
    form_type,
    amendment as is_amendment,
    amends_accession,
    known_date as filed_date,
    known_date_source as filed_date_source,
    coalesce(period_end = report_date, false) as is_primary_period,
    version_seq,
    coalesce(value <> previous_value, false) as value_changed,
    mapping_id,
    taxonomy,
    concept,
    dimensions,
    mapping_confidence,
    mapping_version,
    fact_key,
    pipeline_version,
    ingest_run_id,
    source_file_path,
    file_sha256,
    filing_url
from versioned
