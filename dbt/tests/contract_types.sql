-- The exact type of every Gold column, as Unity Catalog has it, against the
-- contract in models/gold/schema.yml (ADR 19). dbt's own contract check compares
-- a decimal without its precision and scale, so decimal(38,2) passes for
-- decimal(38,10); this does not.
{% set models = [
    ref('dim_company'), ref('dim_mapping'), ref('dim_period'), ref('fct_financials'),
    ref('fct_financials_history'), ref('fct_financials_original'),
    ref('mart_company_comparison'), ref('rpt_mapping_coverage')
] %}
with contract (table_name, column_name, data_type) as (
    values
    {% for model in models %}
    {% set name = model.identifier %}
    {% set node = graph.nodes.get('model.' ~ project_name ~ '.' ~ name, {}) %}
    {% for column in node.get('columns', {}).values() %}
    ({{ sql_string(name) }}, {{ sql_string(column.name) }}, {{ sql_string(column.data_type) }}),
    {% endfor %}
    {% endfor %}
    (null, null, null)
),

actual as (
    select table_name, column_name, full_data_type as data_type
    from {{ target.database }}.information_schema.columns
    where table_schema = '{{ target.schema }}'
)

select
    c.table_name,
    c.column_name,
    c.data_type as contract_type,
    a.data_type as actual_type
from contract as c
left join actual as a
    on c.table_name = a.table_name
    and c.column_name = a.column_name
where c.table_name is not null
    and not (c.data_type <=> a.data_type)
