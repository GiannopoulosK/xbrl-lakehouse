from pyspark.sql import SparkSession

from xbrl_lakehouse.quality.rules import CANDIDATE_FACT_RULES, CandidateFactRules, Rule
from xbrl_lakehouse.quality.schemas import Layer, RuleSpec, Severity
from xbrl_lakehouse.quality.service import QualityRunner


def test_candidate_rules(spark: SparkSession) -> None:
    rows = spark.sql(
        "SELECT * FROM VALUES"
        " ('ok', 'USD', 'monetary', 'duration', 'duration',"
        "  DATE'2024-01-01', DATE'2024-12-31', DATE'2025-02-01', 1.0BD),"
        " ('eps', 'USD/shares', 'monetary', 'duration', 'duration',"
        "  DATE'2024-01-01', DATE'2024-12-31', DATE'2025-02-01', 1.0BD),"
        " ('instant', 'USD', 'monetary', 'instant', 'duration',"
        "  NULL, DATE'2024-12-31', DATE'2025-02-01', 1.0BD),"
        " ('reversed', 'USD', 'monetary', 'duration', 'duration',"
        "  DATE'2025-01-01', DATE'2024-12-31', DATE'2025-02-01', 1.0BD),"
        " ('future', 'USD', 'monetary', 'duration', 'duration',"
        "  DATE'2024-01-01', DATE'2024-12-31', DATE'2024-06-01', 1.0BD),"
        " ('blank', 'USD', 'monetary', 'duration', 'duration',"
        "  DATE'2024-01-01', DATE'2024-12-31', DATE'2025-02-01', NULL)"
        " AS t(id, unit, unit_type, period_type, mapping_period_type,"
        "      period_start, period_end, filed_date, value)"
    )

    failed = {
        rule.spec.rule_id: [r.id for r in rule.failing(rows=rows).collect()]
        for rule in CANDIDATE_FACT_RULES
    }

    assert failed == {
        "unreadable_value": ["blank"],
        "non_currency_unit": ["eps"],
        "wrong_period_type": ["instant"],
        "period_end_before_start": ["reversed"],
        "implausible_period": ["future"],
    }
    non_currency = next(
        r for r in CANDIDATE_FACT_RULES if r.spec.rule_id == "non_currency_unit"
    )
    reason = non_currency.failing(rows=rows).first()
    assert reason is not None
    assert reason.reason == "unit USD/shares is not a currency"


def test_runner_quarantines_a_row_once_under_its_first_rule(
    spark: SparkSession,
) -> None:
    rows = spark.sql(
        "SELECT * FROM VALUES ('a', 'shares', 'monetary', DATE'1980-12-31',"
        " DATE'1981-02-01'), ('b', 'USD', 'monetary', DATE'2024-12-31',"
        " DATE'2025-02-01') AS t(id, unit, unit_type, period_end, filed_date)"
    )
    rules = [
        Rule(
            spec=RuleSpec(
                rule_id="non_currency_unit",
                layer=Layer.SILVER,
                severity=Severity.HARD,
                table_name="t",
                description="unit is a currency",
            ),
            check=CandidateFactRules.non_currency_unit,
        ),
        Rule(
            spec=RuleSpec(
                rule_id="implausible_period",
                layer=Layer.SILVER,
                severity=Severity.HARD,
                table_name="t",
                description="period is plausible",
            ),
            check=CandidateFactRules.implausible_period,
        ),
    ]

    passing, failing = QualityRunner.apply(rows=rows, rules=rules)

    assert [r.id for r in passing.collect()] == ["b"]
    assert passing.columns == rows.columns
    assert [(r.id, r.rule_id) for r in failing.collect()] == [
        ("a", "non_currency_unit")
    ]
