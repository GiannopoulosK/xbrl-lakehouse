select *
from {{ source('silver', 'exchange_rates') }}
where pipeline_version = {{ var('pipeline_version') }}
