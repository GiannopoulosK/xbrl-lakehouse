select *
from {{ source('silver', 'entities') }}
where pipeline_version = {{ var('pipeline_version') }}
