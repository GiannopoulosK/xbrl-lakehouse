select *
from {{ source('silver', 'filings') }}
where pipeline_version = {{ var('pipeline_version') }}
