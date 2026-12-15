{{ config(severity='warn') }}
-- Warning: revenue and total assets are never negative.
select *
from {{ ref('fct_financials_history') }}
where metric in ('revenue', 'total_assets') and value < 0
