{#
  A value as a quoted SQL string literal, with backslashes and quotes escaped
  (Databricks SQL reads backslash escapes in string literals). None is null.
#}
{% macro sql_string(value) %}
  {%- if value is none -%}
    null
  {%- else -%}
    '{{ value | string | replace("\\", "\\\\") | replace("'", "\\'") }}'
  {%- endif -%}
{% endmacro %}
