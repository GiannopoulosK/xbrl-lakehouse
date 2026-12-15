{#
  Appends one row per data test of this run to ops.dq_results, next to the
  Silver rules (ADR 9). The table is created by the metrics task, which runs
  before dbt in the job; on a target where it never ran, the results are only
  logged.
#}
{% macro record_dq_results(results) %}
  {% if not execute %}{{ return('') }}{% endif %}
  {% set table = adapter.get_relation(
      database=target.database, schema=var('ops_schema'), identifier='dq_results') %}
  {% if table is none %}
    {{ log("record_dq_results: " ~ target.database ~ "." ~ var('ops_schema')
        ~ ".dq_results does not exist (run the silver_metrics task first);"
        ~ " test results not recorded", info=True) }}
    {{ return('select 1') }}
  {% endif %}
  {% set run_id = var('run_id') or invocation_id %}
  {% set rows = [] %}
  {% for r in results if r.node.resource_type == 'test' %}
    {% set severity = 'warning' if (r.node.config.severity | lower) == 'warn' else 'hard' %}
    {% set attached = r.node.attached_node.split('.')[-1] if r.node.attached_node else none %}
    {% set failed = r.failures if r.failures is not none else (0 if r.status == 'pass' else -1) %}
    {% set description = r.status ~ ': ' ~ (r.node.description or r.node.name) %}
    {% do rows.append(
      "(" ~ sql_string(run_id) ~ ", " ~ sql_string(r.node.name) ~ ", 'gold', '"
      ~ severity ~ "', " ~ sql_string(attached) ~ ", " ~ failed ~ ", null, "
      ~ sql_string(description) ~ ", " ~ var('pipeline_version')
      ~ ", current_timestamp())"
    ) %}
  {% endfor %}
  {% if rows %}
    insert into {{ table }}
      (run_id, rule_id, layer, severity, table_name, failed_count, checked_count,
       description, pipeline_version, checked_at)
    values {{ rows | join(',\n') }}
  {% else %}
    select 1
  {% endif %}
{% endmacro %}
