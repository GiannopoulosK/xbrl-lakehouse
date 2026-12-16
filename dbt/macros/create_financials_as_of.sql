{#
  gold.financials_as_of(D): for each entity, metric and period, the value a reader
  would have used on date D, given every filing public by then (ADR 10). Filters
  knowledge time only; never selects a pipeline version.

    SELECT * FROM xbrl_lakehouse.gold.financials_as_of(DATE'2025-06-30')
#}
{% macro create_financials_as_of() %}
  {% if not execute %}{{ return('') }}{% endif %}
  {# Every invocation runs the hooks (seed, test, a partial run); the history
     table may not exist yet, or its model may have failed. #}
  {% set history = adapter.get_relation(
      database=target.database, schema=target.schema,
      identifier='fct_financials_history') %}
  {% if history is none %}
    {{ log("create_financials_as_of: " ~ target.schema
        ~ ".fct_financials_history does not exist; function not created", info=True) }}
    {{ return('select 1') }}
  {% endif %}
  create or replace function {{ target.database }}.{{ target.schema }}.financials_as_of(as_of_date date)
  returns table (
      entity_id string,
      metric string,
      period_start date,
      period_end date,
      fiscal_year_label int,
      value decimal(38, 10),
      currency string,
      null_reason string,
      accession_number string,
      form_type string,
      filed_date date,
      version_seq int,
      value_changed boolean
  )
  comment 'Latest value of each entity, metric and period among filings public on or before as_of_date'
  return {{ financials_as_of(history, 'as_of_date') }}
{% endmacro %}

{#
  The function's query, also run by the revision acceptance test: as_of_date is
  a SQL date expression or the function's parameter name.
#}
{% macro financials_as_of(history, as_of_date) %}
      select
          entity_id, metric, period_start, period_end, fiscal_year_label, value,
          currency, null_reason, accession_number, form_type, filed_date,
          version_seq, value_changed
      from {{ history }}
      where filed_date <= {{ as_of_date }}
      qualify row_number() over (
          partition by entity_id, metric, period_end
          order by value is not null desc, version_seq desc
      ) = 1
{% endmacro %}
