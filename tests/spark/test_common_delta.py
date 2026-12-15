from pathlib import Path

from pyspark.sql import SparkSession

from xbrl_lakehouse.common.delta import DeltaHistory


def test_totals_sum_the_metrics_of_matching_commits_after_a_version(
    spark: SparkSession, tmp_path: Path
) -> None:
    spark.sql("CREATE DATABASE IF NOT EXISTS delta_history")
    table = "spark_catalog.delta_history.t"
    spark.sql(f"DROP TABLE IF EXISTS {table}")
    spark.sql(f"CREATE TABLE {table} (a BIGINT) USING DELTA")
    history = DeltaHistory(spark=spark, table=table)
    spark.range(2).withColumnRenamed("id", "a").write.mode("append").saveAsTable(table)
    before = history.latest_version()
    source = tmp_path / "in"
    spark.range(3).withColumnRenamed("id", "a").write.json(str(source))

    for _ in range(2):  # the second run finds no new files and commits nothing
        (
            spark.readStream.schema("a bigint")
            .json(str(source))
            .writeStream.option("checkpointLocation", str(tmp_path / "checkpoint"))
            .trigger(availableNow=True)
            .toTable(table)
            .awaitTermination()
        )

    streamed = history.totals(
        since=before,
        operations={DeltaHistory.STREAMING_UPDATE},
        metrics=("numOutputRows",),
    )
    everything = history.totals(
        since=-1, operations={DeltaHistory.STREAMING_UPDATE}, metrics=("numOutputRows",)
    )
    assert streamed == {"numOutputRows": 3}
    assert everything == streamed
    assert history.totals(
        since=-1, operations={DeltaHistory.MERGE}, metrics=("numOutputRows",)
    ) == {"numOutputRows": 0}
