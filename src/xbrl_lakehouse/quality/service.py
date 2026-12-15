from collections.abc import Sequence

from pyspark.sql import DataFrame, SparkSession, functions as sf

from xbrl_lakehouse.quality.rules import Rule
from xbrl_lakehouse.quality.schemas import RuleResult, RuleSpec
from xbrl_lakehouse.quality.tables import DQ_RESULTS


class QualityRunner:
    """Applies hard rules to a DataFrame (ADR 9)."""

    @staticmethod
    def apply(*, rows: DataFrame, rules: Sequence[Rule]) -> tuple[DataFrame, DataFrame]:
        """Split rows into those that pass every rule and those that fail one.

        The failing rows carry `rule_id` and `reason` of the first rule each
        fails, so a row is quarantined once. One projection for all the rules,
        so the plan does not grow with their number.
        """
        checks = [(rule.spec.rule_id, *rule.fails()) for rule in rules]
        nothing = sf.lit(None).cast("string")
        rule_id = sf.coalesce(
            *(sf.when(failed, sf.lit(rid)) for rid, failed, _ in checks), nothing
        )
        reason = sf.coalesce(
            *(sf.when(failed, why) for _, failed, why in checks), nothing
        )
        flagged = rows.withColumns({"rule_id": rule_id, "reason": reason})
        passing = flagged.where(sf.col("rule_id").isNull()).drop("rule_id", "reason")
        return passing, flagged.where(sf.col("rule_id").isNotNull())

    @staticmethod
    def count(*, rows: DataFrame, rules: Sequence[Rule]) -> list[RuleResult]:
        """Each rule's failing rows, for rules that only flag. One aggregation
        for all the rules; checked_count is every row. A row may fail several
        rules and counts for each."""
        checked = sf.count(sf.lit(1)).alias("checked")
        failed = [
            sf.sum(sf.when(rule.fails()[0], 1).otherwise(0)).alias(f"rule_{i}")
            for i, rule in enumerate(rules)
        ]
        totals = rows.agg(checked, *failed).collect()[0]
        return [
            RuleResult(
                rule=rule.spec,
                failed_count=int(totals[f"rule_{i}"] or 0),
                checked_count=int(totals["checked"]),
            )
            for i, rule in enumerate(rules)
        ]


class QualityRecorder:
    """Appends rule outcomes to ops.dq_results."""

    def __init__(self, *, spark: SparkSession, table: str) -> None:
        self._spark = spark
        self._table = table

    def record(
        self,
        *,
        run_id: str,
        results: Sequence[RuleResult],
        pipeline_version: int | None = None,
    ) -> None:
        DQ_RESULTS.create(spark=self._spark, full_name=self._table)
        if not results:
            return
        rows = [
            (
                run_id,
                r.rule.rule_id,
                r.rule.layer.value,
                r.rule.severity.value,
                r.rule.table_name,
                r.failed_count,
                r.checked_count,
                r.rule.description,
                pipeline_version,
            )
            for r in results
        ]
        columns = self._spark.table(self._table).columns
        frame = self._spark.createDataFrame(
            rows,
            "run_id string, rule_id string, layer string, severity string,"
            " table_name string, failed_count bigint, checked_count bigint,"
            " description string, pipeline_version int",
        ).withColumn("checked_at", sf.current_timestamp())
        frame.select(*columns).write.mode("append").saveAsTable(self._table)

    @staticmethod
    def result(
        *, rule: RuleSpec, failed: int, checked: int | None = None
    ) -> RuleResult:
        return RuleResult(rule=rule, failed_count=failed, checked_count=checked)
