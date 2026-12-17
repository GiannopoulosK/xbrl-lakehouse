select *
from {{ source('silver', 'metric_values') }}
where pipeline_version = {{ var('pipeline_version') }}
