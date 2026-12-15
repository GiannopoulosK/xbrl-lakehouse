{#
  The fiscal year a period ends in, from its end date (ADR 10). A fiscal year
  is labelled by the calendar year it ends in, except that a 52/53-week year
  ending in the first days of January belongs to the year before. So Apple's
  year ending 2024-09-28 is 2024, and Walmart's ending 2026-01-31 is 2026, as
  both companies name them. EDGAR's fy field describes the filing, not the
  period, and is never used.
#}
{% macro fiscal_year_label(period_end) -%}
  year(date_sub({{ period_end }}, 7))
{%- endmacro %}
