-- Every mapping version: Gold's rows name the one they used. The mapping has no
-- pipeline version.
select *
from {{ source('silver', 'metric_mapping') }}
