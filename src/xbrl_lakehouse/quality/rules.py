from collections.abc import Callable

from pyspark.sql import Column, DataFrame, functions as sf

from xbrl_lakehouse.quality.schemas import Layer, RuleSpec, Severity

# A rule's check: the condition a row fails, and why in words. Built on demand,
# because classic PySpark needs a running session to build a Column.
Check = Callable[[], tuple[Column, Column]]


class Rule:
    """A named row-level check (ADR 9). `failing` returns the rows of a DataFrame
    that fail it, with a `reason` column. Rules are pure and tested locally;
    QualityRunner applies several in one pass."""

    def __init__(self, *, spec: RuleSpec, check: Check) -> None:
        self.spec = spec
        self.check = check

    def __repr__(self) -> str:
        return f"Rule({self.spec.rule_id!r})"

    def fails(self) -> tuple[Column, Column]:
        """The condition, true only for a failing row (null counts as passing),
        and the reason."""
        condition, reason = self.check()
        return sf.coalesce(condition, sf.lit(False)), reason

    def failing(self, *, rows: DataFrame) -> DataFrame:
        condition, reason = self.fails()
        return rows.where(condition).withColumn("reason", reason)


class CandidateFactRules:
    """Hard rules on candidate facts: facts of mapped concepts, joined to their
    mapping row, before the metric resolution. A failing fact is quarantined and
    takes no part in the resolution (ADR 9).

    The fact key fields are not checked here: the Company Facts parser already
    drops a fact without an entity, concept, unit, period end or accession.
    """

    # ISO 4217 codes are three capital letters. A unit such as USD/shares or
    # shares fails; whether the letters name a real currency is not checked.
    CURRENCY = r"^[A-Z]{3}$"
    EARLIEST_YEAR = 1990
    COMMON_INCOME = "NetIncomeLossAvailableToCommonStockholdersBasic"
    # Relative difference allowed between two figures that should be equal: they
    # are rounded separately (Boston Scientific: 1,853M against 1,846M + 8M).
    ROUNDING = 1000
    TOTAL_EQUITY = (
        "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"
    )

    @staticmethod
    def unreadable_value() -> tuple[Column, Column]:
        """No value: the file's value was not a number, or did not fit
        DECIMAL(38,10). Resolving it would give a metric a null value without a
        null reason."""
        return (
            sf.col("value").isNull(),
            sf.lit("the value is missing, not a number, or too large"),
        )

    @staticmethod
    def non_currency_unit() -> tuple[Column, Column]:
        return (
            (sf.col("unit_type") == "monetary")
            & ~sf.col("unit").rlike(CandidateFactRules.CURRENCY),
            sf.concat(sf.lit("unit "), sf.col("unit"), sf.lit(" is not a currency")),
        )

    @staticmethod
    def wrong_period_type() -> tuple[Column, Column]:
        return (
            sf.col("period_type") != sf.col("mapping_period_type"),
            sf.concat(
                sf.lit("a "),
                sf.col("period_type"),
                sf.lit(" fact for a "),
                sf.col("mapping_period_type"),
                sf.lit(" metric"),
            ),
        )

    @staticmethod
    def period_end_before_start() -> tuple[Column, Column]:
        return (
            sf.col("period_start") > sf.col("period_end"),
            sf.lit("period ends before it starts"),
        )

    @staticmethod
    def implausible_period() -> tuple[Column, Column]:
        """A period ending before 1990 or after the filing that reported it."""
        return (
            (sf.year("period_end") < CandidateFactRules.EARLIEST_YEAR)
            | (sf.col("period_end") > sf.col("filed_date")),
            sf.lit("period ends before 1990 or after its filing date"),
        )

    @staticmethod
    def net_income_not_verified() -> tuple[Column, Column]:
        """Net income available to common stockholders, used for net income by the
        global mapping row when a filing has no NetIncomeLoss, that is not shown
        to be net income: ProfitLoss less the non-controlling interests' share
        (zero if not tagged), within 0.1%. Preferred dividends and participating
        securities make it smaller. A company row was reviewed, so it is not
        checked; nor is a filing that reports NetIncomeLoss, which wins anyway."""
        profit = sf.col("profit_loss")
        net = profit - sf.coalesce(sf.col("noncontrolling_income"), sf.lit(0))
        verified = sf.coalesce(
            sf.abs(sf.col("value") - net) * CandidateFactRules.ROUNDING
            <= sf.abs(profit),
            sf.lit(False),
        )
        return (
            (sf.col("concept") == CandidateFactRules.COMMON_INCOME)
            & sf.col("entity_scope").isNull()
            & ~sf.coalesce(sf.col("net_income_reported"), sf.lit(False))
            & ~verified,
            sf.when(
                profit.isNull(),
                sf.lit("no ProfitLoss to check it against"),
            ).otherwise(
                sf.concat(
                    sf.lit("ProfitLoss less non-controlling interests is "),
                    net.cast("decimal(38,0)").cast("string"),
                )
            ),
        )

    @staticmethod
    def nonpositive_total() -> tuple[Column, Column]:
        """Total assets, or the balance sheet total, of zero or less: never a real
        balance sheet. Bank of America's FY2010 10-K states 0 for its 2008 assets."""
        return (
            sf.col("canonical_metric").isin("total_assets", "liabilities_and_equity")
            & (sf.col("value") <= 0),
            sf.lit("a balance sheet total of zero or less"),
        )

    @staticmethod
    def total_equity_below_parent() -> tuple[Column, Column]:
        """Equity including non-controlling interests, at less than half of the
        parent's equity in the same filing (`parent_equity`). Some filers tag
        another figure, usually accumulated other comprehensive income, with the
        concept for the total. Non-controlling interests are rarely minus half of
        the parent's equity; where the filing reports them
        (`noncontrolling_interest`) and they make up the difference, the value
        passes (Carvana: 243M, -627M, -384M)."""
        explained = sf.coalesce(
            sf.col("value")
            == sf.col("parent_equity") + sf.col("noncontrolling_interest"),
            sf.lit(False),
        )
        return (
            (sf.col("concept") == CandidateFactRules.TOTAL_EQUITY)
            & (sf.col("parent_equity") > 0)
            & (sf.col("value") * 2 < sf.col("parent_equity"))
            & ~explained,
            sf.concat(
                sf.lit("less than half of the parent's equity, "),
                sf.col("parent_equity").cast("decimal(38,0)").cast("string"),
            ),
        )


# Applied to candidate facts before the resolution, in this order. A fact that
# fails one rule is quarantined once, under the first rule it fails.
CANDIDATE_FACT_RULES = (
    Rule(
        spec=RuleSpec(
            rule_id="unreadable_value",
            layer=Layer.SILVER,
            severity=Severity.HARD,
            table_name="silver.facts",
            description="The fact has a numeric value that fits DECIMAL(38,10)",
        ),
        check=CandidateFactRules.unreadable_value,
    ),
    Rule(
        spec=RuleSpec(
            rule_id="non_currency_unit",
            layer=Layer.SILVER,
            severity=Severity.HARD,
            table_name="silver.facts",
            description="A monetary metric's fact has an ISO 4217 currency unit",
        ),
        check=CandidateFactRules.non_currency_unit,
    ),
    Rule(
        spec=RuleSpec(
            rule_id="wrong_period_type",
            layer=Layer.SILVER,
            severity=Severity.HARD,
            table_name="silver.facts",
            description="The fact's period type (instant or duration) is the metric's",
        ),
        check=CandidateFactRules.wrong_period_type,
    ),
    Rule(
        spec=RuleSpec(
            rule_id="period_end_before_start",
            layer=Layer.SILVER,
            severity=Severity.HARD,
            table_name="silver.facts",
            description="The period ends on or after it starts",
        ),
        check=CandidateFactRules.period_end_before_start,
    ),
    Rule(
        spec=RuleSpec(
            rule_id="implausible_period",
            layer=Layer.SILVER,
            severity=Severity.HARD,
            table_name="silver.facts",
            description="The period ends after 1990 and on or before its filing date",
        ),
        check=CandidateFactRules.implausible_period,
    ),
    Rule(
        spec=RuleSpec(
            rule_id="net_income_not_verified",
            layer=Layer.SILVER,
            severity=Severity.HARD,
            table_name="silver.facts",
            description="Net income available to common stockholders stands in for"
            " net income only where it equals ProfitLoss less the non-controlling"
            " interests' share",
        ),
        check=CandidateFactRules.net_income_not_verified,
    ),
    Rule(
        spec=RuleSpec(
            rule_id="nonpositive_total",
            layer=Layer.SILVER,
            severity=Severity.HARD,
            table_name="silver.facts",
            description="Total assets and the balance sheet total are positive",
        ),
        check=CandidateFactRules.nonpositive_total,
    ),
    Rule(
        spec=RuleSpec(
            rule_id="total_equity_below_parent",
            layer=Layer.SILVER,
            severity=Severity.HARD,
            table_name="silver.facts",
            description="Equity including non-controlling interests is at least half"
            " of the parent's equity in the same filing",
        ),
        check=CandidateFactRules.total_equity_below_parent,
    ),
)

# Checked by the resolution itself, not by a row filter.
CONFLICTING_VALUES = RuleSpec(
    rule_id="conflicting_values",
    layer=Layer.SILVER,
    severity=Severity.HARD,
    table_name="silver.metric_values",
    description="One filing reports one value for a metric and period at the best"
    " priority present; different values block the metric value",
)
METRIC_NOT_REPORTED = RuleSpec(
    rule_id="metric_not_reported",
    layer=Layer.SILVER,
    severity=Severity.WARNING,
    table_name="silver.metric_values",
    description="An annual report has a value for each metric for its own fiscal"
    " year; a missing one is an explicit null with reason not_reported",
)
REPORT_WITHOUT_OWN_YEAR = RuleSpec(
    rule_id="report_without_own_year",
    layer=Layer.SILVER,
    severity=Severity.WARNING,
    table_name="silver.filings",
    description="An original 10-K or ESEF annual report with annual facts has facts"
    " ending on its report date; if not, none of its metrics is expected, so none"
    " is reported missing",
)
