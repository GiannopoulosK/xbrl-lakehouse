from collections.abc import Collection, Sequence

from pyspark.sql import SparkSession, functions as sf

from xbrl_lakehouse.common.tables import TableDefinition


class DeltaHistory:
    """Row counts from a Delta table's history.

    Stream progress counts are not reliable on serverless (ADR 6), and work done
    inside a stream (foreachBatch) cannot return its own counts. The table's
    history records what each commit wrote, so counts come from there.
    """

    # Operations a stream records: an append, and a MERGE run in foreachBatch.
    STREAMING_UPDATE = "STREAMING UPDATE"
    MERGE = "MERGE"

    def __init__(self, *, spark: SparkSession, table: str) -> None:
        self._spark = spark
        self._table = TableDefinition.quote_name(full_name=table)

    def latest_version(self) -> int:
        latest = self._spark.sql(f"DESCRIBE HISTORY {self._table} LIMIT 1").collect()
        return int(latest[0]["version"])

    def totals(
        self, *, since: int, operations: Collection[str], metrics: Sequence[str]
    ) -> dict[str, int]:
        """The sum of each operation metric over the commits after version `since`
        whose operation is one of `operations`. A metric a commit lacks counts 0."""
        history = self._spark.sql(f"DESCRIBE HISTORY {self._table}").where(
            (sf.col("version") > since) & sf.col("operation").isin(*operations)
        )
        totals = dict.fromkeys(metrics, 0)
        for row in history.select("operationMetrics").collect():
            recorded = row["operationMetrics"] or {}
            for metric in metrics:
                totals[metric] += int(recorded.get(metric, 0))
        return totals
