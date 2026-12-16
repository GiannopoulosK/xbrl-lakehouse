{{ config(severity='warn') }}
-- Warning: the concept behind a company's values changed from one fiscal year to
-- the next, as each year's own annual report first gave it: a comparability risk.
-- The coverage report shows each change in context.
select *
from {{ ref('rpt_mapping_coverage') }}
where concept_changed
