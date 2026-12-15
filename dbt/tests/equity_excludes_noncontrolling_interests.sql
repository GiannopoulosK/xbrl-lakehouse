{{ config(severity='warn') }}
-- Warning: total_equity came from a concept that excludes non-controlling interests
-- while the same filing reports such interests. Explains an equation failure.
select h.entity_id, h.period_end, h.accession_number, h.value as total_equity, f.value as noncontrolling_interest
from {{ ref('fct_financials_history') }} as h
join {{ source('silver', 'facts') }} as f
    on f.entity_id = h.entity_id
    and f.accession_number = h.accession_number
    and f.period_end = h.period_end
    and f.period_start is null
    and f.taxonomy = 'us-gaap'
    and f.concept = 'MinorityInterest'
    and f.pipeline_version = h.pipeline_version
where h.metric = 'total_equity'
    -- By concept, not mapping_id: a company-specific row for the same concept has
    -- its CIK in the id.
    and h.taxonomy = 'us-gaap'
    and h.concept = 'StockholdersEquity'
    and f.value <> 0
