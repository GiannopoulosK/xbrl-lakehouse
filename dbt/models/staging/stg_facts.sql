select *
from {{ source('silver', 'facts') }}
where pipeline_version = {{ var('pipeline_version') }}
