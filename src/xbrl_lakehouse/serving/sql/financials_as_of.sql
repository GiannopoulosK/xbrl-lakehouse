-- The Postgres form of the dbt macro financials_as_of (ADR 10): what a reader would
-- have used on a date, given every filing public by then.
CREATE FUNCTION financials_as_of(as_of_date date)
RETURNS SETOF fct_financials_history
LANGUAGE sql STABLE
BEGIN ATOMIC
    SELECT DISTINCT ON (h.entity_id, h.metric, h.period_end) h.*
    FROM fct_financials_history AS h
    WHERE h.filed_date <= as_of_date
    ORDER BY h.entity_id, h.metric, h.period_end,
             (h.value IS NOT NULL) DESC, h.version_seq DESC;
END;
