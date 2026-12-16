import logging
from collections.abc import Sequence
from functools import reduce

from pyspark.sql import DataFrame, SparkSession, Window, functions as sf

from xbrl_lakehouse.bronze.rules import (
    DOWNLOAD_RULES,
    LANDED_FILE_RULES,
    MANIFEST_RULES,
)
from xbrl_lakehouse.bronze.schemas import BronzeConfig
from xbrl_lakehouse.bronze.tables import EDGAR_FSDS
from xbrl_lakehouse.ingest.schemas import FileStatus
from xbrl_lakehouse.quality.rules import Rule
from xbrl_lakehouse.quality.schemas import RuleResult
from xbrl_lakehouse.quality.service import QualityRecorder, QualityRunner

logger = logging.getLogger(__name__)


class BronzeQualityChecker:
    """Runs the Bronze rules after a load and records them in ops.dq_results
    (ADR 9). Nothing is blocked: failures are counted and logged (ADR 5).

    The rules run over the whole Bronze and manifest tables, not just this run's
    rows: a few files land per download, so the pass is cheap, and the counts
    state where things stand, for instance that a file is still missing.

    The row sets are built by static methods from DataFrames with the table
    columns, so they are tested locally. Each carries a `subject` column that
    names the row in log messages.
    """

    EXAMPLES = 5

    def __init__(self, *, spark: SparkSession, config: BronzeConfig) -> None:
        self._spark = spark
        self._config = config

    @staticmethod
    def landed_files(*, files: DataFrame, manifest: DataFrame) -> DataFrame:
        """Bronze file rows, of every source, with manifest_sha256: the hash in the upload record
        for the same path, null when no manifest has one."""
        uploads = (
            manifest.where(sf.col("status") == FileStatus.UPLOADED.value)
            .groupBy("path")
            .agg(sf.min("sha256").alias("manifest_sha256"))
        )
        return (
            files.join(uploads, files["file_path"] == uploads["path"], "left")
            .drop("path")
            .withColumn("subject", sf.col("file_path"))
        )

    @staticmethod
    def manifest_records(*, manifest: DataFrame, loaded_paths: DataFrame) -> DataFrame:
        """Manifest rows, with `loaded`: whether a Bronze row has the path
        (loaded_paths: the file_path of every Bronze row)."""
        loaded = loaded_paths.select(sf.col("file_path").alias("path")).distinct()
        return (
            manifest.join(loaded.withColumn("is_loaded", sf.lit(True)), "path", "left")
            .withColumn("loaded", sf.coalesce(sf.col("is_loaded"), sf.lit(False)))
            .drop("is_loaded")
            .withColumn(
                "subject",
                sf.coalesce(sf.col("path"), sf.col("source_url"), sf.col("dataset")),
            )
        )

    @staticmethod
    def latest_downloads(*, manifest: DataFrame) -> DataFrame:
        """The latest manifest row of each file the downloader tried: entity,
        dataset and source URL. A submissions document that was uploaded but
        could not be read has an uploaded and a failed row in one run; the failed
        one is recorded after, and wins a tie."""
        latest = Window.partitionBy(
            "entity_id", "dataset", sf.coalesce(sf.col("source_url"), sf.lit(""))
        ).orderBy(
            sf.col("fetched_at").desc(),
            sf.col("ingest_run_id").desc(),
            (sf.col("status") == FileStatus.FAILED.value).desc(),
        )
        return (
            manifest.withColumn("_n", sf.row_number().over(latest))
            .where(sf.col("_n") == 1)
            .drop("_n")
            .withColumn(
                "subject",
                sf.coalesce(
                    sf.col("source_url"),
                    sf.concat_ws(" ", sf.col("entity_id"), sf.col("dataset")),
                ),
            )
        )

    @staticmethod
    def checks(
        *, files: DataFrame, manifest: DataFrame, fsds: DataFrame
    ) -> list[tuple[DataFrame, Sequence[Rule]]]:
        """Each row set with the rules that run on it. The landed-file rules read
        file content, so they cover the JSON files; a data sets quarter (fsds,
        bronze.edgar_fsds rows) counts only as loaded."""
        loaded_paths = files.select("file_path").unionByName(fsds.select("file_path"))
        return [
            (
                BronzeQualityChecker.landed_files(files=files, manifest=manifest),
                LANDED_FILE_RULES,
            ),
            (
                BronzeQualityChecker.manifest_records(
                    manifest=manifest, loaded_paths=loaded_paths
                ),
                MANIFEST_RULES,
            ),
            (BronzeQualityChecker.latest_downloads(manifest=manifest), DOWNLOAD_RULES),
        ]

    @staticmethod
    def results(
        *, files: DataFrame, manifest: DataFrame, fsds: DataFrame
    ) -> list[RuleResult]:
        results: list[RuleResult] = []
        for rows, rules in BronzeQualityChecker.checks(
            files=files, manifest=manifest, fsds=fsds
        ):
            results += QualityRunner.count(rows=rows, rules=rules)
        return results

    def run(self) -> list[RuleResult]:
        """Check the Bronze tables, log each failing rule with a few examples,
        and append the results to ops.dq_results."""
        config = self._config
        # A table is missing only if its stream has never run on this target.
        for stream in config.file_streams:
            stream.definition.create(spark=self._spark, full_name=stream.table)
        files = reduce(
            DataFrame.unionByName,
            (self._spark.table(s.table) for s in config.file_streams),
        )
        manifest = self._spark.table(config.manifest.table)
        # Missing only if the data sets loader has never run on this target.
        EDGAR_FSDS.create(spark=self._spark, full_name=config.fsds_table)
        fsds = self._spark.table(config.fsds_table)
        results: list[RuleResult] = []
        for rows, rules in self.checks(files=files, manifest=manifest, fsds=fsds):
            counted = QualityRunner.count(rows=rows, rules=rules)
            results += counted
            for rule, result in zip(rules, counted, strict=True):
                if result.failed_count:
                    self._warn(rows=rows, rule=rule, result=result)
        QualityRecorder(spark=self._spark, table=config.dq_results).record(
            run_id=config.run_id, results=results
        )
        return results

    def _warn(self, *, rows: DataFrame, rule: Rule, result: RuleResult) -> None:
        examples = [
            f"{row['subject']} ({row['reason']})"
            for row in rule.failing(rows=rows)
            .select("subject", "reason")
            .limit(self.EXAMPLES)
            .collect()
        ]
        logger.warning(
            "%s: %d of %d rows fail. %s",
            rule.spec.rule_id,
            result.failed_count,
            result.checked_count,
            "; ".join(examples),
        )
