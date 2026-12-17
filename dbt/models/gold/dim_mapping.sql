{#
  One row per mapping row and version (ADR 8): which concept gives a metric, in
  which order of preference, and why. fct_financials_history joins to it on
  mapping_id and mapping_version.
#}
select
    mapping_id,
    mapping_version,
    canonical_metric as metric,
    taxonomy,
    concept,
    dimensions,
    entity_scope as entity_id,
    priority,
    mapping_confidence,
    mapping_rationale
from {{ ref('stg_metric_mapping') }}
