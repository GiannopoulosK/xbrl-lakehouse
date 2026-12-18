from datetime import date
from decimal import Decimal
from typing import Any

from pyspark.sql import SparkSession

from xbrl_lakehouse.quality.rules import CANDIDATE_FACT_RULES, CandidateFactRules, Rule
from xbrl_lakehouse.quality.schemas import Layer, RuleSpec, Severity
from xbrl_lakehouse.quality.service import QualityRunner

CANDIDATE_SCHEMA = (
    "id string, unit string, unit_type string, period_type string,"
    " mapping_period_type string, period_start date, period_end date,"
    " filed_date date, value decimal(38,10), concept string, canonical_metric string,"
    " entity_scope string, parent_equity decimal(38,10),"
    " noncontrolling_interest decimal(38,10), net_income_reported boolean,"
    " profit_loss decimal(38,10), noncontrolling_income decimal(38,10)"
)


def candidate(**overrides: Any) -> dict[str, Any]:
    """A candidate fact as MetricResolver.candidates gives it: a revenue fact
    that passes every rule, unless overridden."""
    row: dict[str, Any] = {
        "unit": "USD",
        "unit_type": "monetary",
        "period_type": "duration",
        "mapping_period_type": "duration",
        "period_start": date(2024, 1, 1),
        "period_end": date(2024, 12, 31),
        "filed_date": date(2025, 2, 1),
        "value": Decimal("1"),
        "concept": "Revenues",
        "canonical_metric": "revenue",
        "entity_scope": None,
        "parent_equity": None,
        "noncontrolling_interest": None,
        "net_income_reported": None,
        "profit_loss": None,
        "noncontrolling_income": None,
    }
    row.update(overrides)
    return row


def test_candidate_rules(spark: SparkSession) -> None:
    equity = {
        "period_type": "instant",
        "mapping_period_type": "instant",
        "period_start": None,
        "concept": CandidateFactRules.TOTAL_EQUITY,
        "canonical_metric": "total_equity",
    }
    common = {
        "concept": CandidateFactRules.COMMON_INCOME,
        "canonical_metric": "net_income",
        "net_income_reported": False,
    }
    cases = {
        "ok": candidate(),
        "eps": candidate(unit="USD/shares"),
        "instant": candidate(period_type="instant"),
        "reversed": candidate(period_start=date(2025, 1, 1)),
        "future": candidate(filed_date=date(2024, 6, 1)),
        "blank": candidate(value=None),
        "zero": candidate(
            **{**equity, "concept": "Assets", "canonical_metric": "total_assets"},
            value=Decimal("0"),
        ),
        # Accumulated other comprehensive income under the concept for the total.
        "aoci": candidate(**equity, value=Decimal("-3"), parent_equity=Decimal("60")),
        "minority": candidate(
            **equity, value=Decimal("55"), parent_equity=Decimal("60")
        ),
        # Carvana: its non-controlling interests make up the difference.
        "up_c": candidate(
            **equity,
            value=Decimal("-384"),
            parent_equity=Decimal("243"),
            noncontrolling_interest=Decimal("-627"),
        ),
        "deficit": candidate(
            **equity, value=Decimal("-70"), parent_equity=Decimal("-60")
        ),
        # Boston Scientific: 1,846 less -8 is 1,854, rounded apart from 1,853.
        "common_rounded": candidate(
            **common,
            value=Decimal("1853"),
            profit_loss=Decimal("1846"),
            noncontrolling_income=Decimal("-8"),
        ),
        "common_without_minority": candidate(
            **common, value=Decimal("500"), profit_loss=Decimal("500")
        ),
        # Preferred dividends: smaller than net income.
        "common_preferred": candidate(
            **common, value=Decimal("11223"), profit_loss=Decimal("11495")
        ),
        "common_unchecked": candidate(**common, value=Decimal("100")),
        "common_beside_net_income": candidate(
            **{**common, "net_income_reported": True}, value=Decimal("100")
        ),
        "common_company_row": candidate(
            **common, value=Decimal("100"), entity_scope="0000027419"
        ),
    }
    rows = spark.createDataFrame(
        [{"id": key, **values} for key, values in cases.items()], CANDIDATE_SCHEMA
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
        "net_income_not_verified": ["common_preferred", "common_unchecked"],
        "nonpositive_total": ["zero"],
        "total_equity_below_parent": ["aoci"],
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
