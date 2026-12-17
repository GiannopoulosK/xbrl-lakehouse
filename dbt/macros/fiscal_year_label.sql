{#
  The fiscal year a period belongs to, from its end date, as the company names
  it (ADR 10, ADR 17). EDGAR's fy field is not used: it describes the filing, not
  the period, and the data sets often state it a year off.

  named_by 'end' (most companies): the calendar year the period ends in, except
  that a 52/53-week year ending in the first days of January belongs to the year
  before. Apple's year ending 2024-09-28 is 2024, Walmart's ending 2026-01-31 is
  2026.

  named_by 'start': the calendar year the period starts in, from its end date so
  that a balance sheet date gets the same label as its year. A start in the last
  days of December belongs to the year after. Target's year ending 2025-02-01 is
  2024.
#}
{% macro fiscal_year_label(period_end, named_by) -%}
  case
    when {{ named_by }} = 'start'
      then year(date_add(add_months({{ period_end }}, -12), 8))
    else year(date_sub({{ period_end }}, 7))
  end
{%- endmacro %}
