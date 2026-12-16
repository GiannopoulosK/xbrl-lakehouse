import logging
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pyspark.sql import DataFrame, SparkSession, functions as sf

from tests.spark.conftest import (
    ESEF_FIXTURES,
    FIXTURES,
    Landing,
    ecb_rows,
    edgar_rows,
    esef_rows,
    fsds_rows,
    manifest_rows,
    unfrozen_history_files,
)
from xbrl_lakehouse.bronze.financial_statements import FinancialStatementsLoader
from xbrl_lakehouse.bronze.quality import BronzeQualityChecker
from xbrl_lakehouse.bronze.rules import (
    DOWNLOAD_RULES,
    LANDED_FILE_RULES,
    MANIFEST_RULES,
)
from xbrl_lakehouse.bronze.schemas import BronzeConfig
from xbrl_lakehouse.quality.schemas import RuleResult
from xbrl_lakehouse.quality.service import QualityRunner

FILES = len(list(FIXTURES.glob("*.json")))
QUARTERS = len(list(FIXTURES.glob("fsds_*.zip")))


def failed(*, results: list[RuleResult]) -> dict[str, int]:
    return {r.rule.rule_id: r.failed_count for r in results}


def checked(*, results: list[RuleResult]) -> dict[str, int | None]:
    return {r.rule.rule_id: r.checked_count for r in results}


def test_a_clean_download_fails_only_on_the_files_that_could_not_be_fetched(
    spark: SparkSession, landing: Landing
) -> None:
    edgar = edgar_rows(spark=spark, root=landing.root)
    manifest = manifest_rows(spark=spark, root=landing.root)
    fsds = fsds_rows(spark=spark, root=landing.root)

    results = BronzeQualityChecker.results(files=edgar, manifest=manifest, fsds=fsds)

    missing = len(unfrozen_history_files())
    assert [r.rule.rule_id for r in results] == [
        rule.spec.rule_id
        for rule in (*LANDED_FILE_RULES, *MANIFEST_RULES, *DOWNLOAD_RULES)
    ]
    assert failed(results=results) == {
        "file_without_manifest_record": 0,
        "file_hash_mismatch": 0,
        "content_not_utf8": 0,
        "path_outside_layout": 0,
        "manifest_unexpected_fields": 0,
        "uploaded_file_not_loaded": 0,
        "latest_download_failed": missing,
    }
    assert checked(results=results)["file_hash_mismatch"] == FILES
    # Data sets quarters count as loaded, but have no landed-file checks.
    assert checked(results=results)["uploaded_file_not_loaded"] == (
        FILES + QUARTERS + missing
    )
    assert checked(results=results)["latest_download_failed"] == (
        FILES + QUARTERS + missing
    )
    assert all(
        r.rule.layer == "bronze" and r.rule.severity == "warning" for r in results
    )


def test_a_clean_esef_download_passes_every_rule(
    spark: SparkSession, esef_landing: Landing
) -> None:
    """An index file's entity is all, which the layout rule accepts."""
    files = esef_rows(spark=spark, root=esef_landing.root)
    manifest = manifest_rows(spark=spark, root=esef_landing.root)
    no_fsds = fsds_rows(spark=spark, root=esef_landing.root)

    results = BronzeQualityChecker.results(files=files, manifest=manifest, fsds=no_fsds)

    assert set(failed(results=results).values()) == {0}
    assert checked(results=results)["path_outside_layout"] == len(
        list(ESEF_FIXTURES.glob("*.json"))
    )


def test_a_clean_ecb_download_passes_every_rule(
    spark: SparkSession, ecb_landing: Landing
) -> None:
    files = ecb_rows(spark=spark, root=ecb_landing.root)
    manifest = manifest_rows(spark=spark, root=ecb_landing.root)
    no_fsds = fsds_rows(spark=spark, root=ecb_landing.root)

    results = BronzeQualityChecker.results(files=files, manifest=manifest, fsds=no_fsds)

    assert set(failed(results=results).values()) == {0}
    assert checked(results=results)["path_outside_layout"] == 2


def test_each_rule_catches_its_case(
    spark: SparkSession, landing: Landing, tmp_path: Path
) -> None:
    edgar = edgar_rows(spark=spark, root=landing.root)
    manifest = manifest_rows(spark=spark, root=landing.root)
    paths = sorted(r.file_path for r in edgar.select("file_path").collect())
    retried = unfrozen_history_files()[0]

    # Files Bronze has that no manifest describes correctly.
    run_dir = tmp_path / "edgar" / "2026-12-14" / "stray"
    run_dir.mkdir(parents=True)
    (run_dir / "companyfacts_CIK0000000001.json").write_bytes(b'{"x": "\xff"}')
    bad_date = tmp_path / "edgar" / "14-12-2026" / "r"
    bad_date.mkdir(parents=True)
    (bad_date / "companyfacts_CIK0000000002.json").write_bytes(b"{}")
    extra = edgar_rows(spark=spark, root=tmp_path)
    edgar = edgar.where(sf.col("file_path") != paths[0]).unionByName(extra)
    # The manifest: one wrong hash, one unexpected field, and a later run that
    # fetched one of the failed files.
    manifest = manifest.withColumns(
        {
            "sha256": sf.when(sf.col("path") == paths[1], sf.lit("0" * 64)).otherwise(
                sf.col("sha256")
            ),
            "_rescued_data": sf.when(
                sf.col("path") == paths[2], sf.lit('{"extra": 1}')
            ).otherwise(sf.col("_rescued_data")),
        }
    )
    fixed = manifest.where(sf.col("source_url").endswith(retried)).withColumns(
        {
            "status": sf.lit("unchanged"),
            "error": sf.lit(None).cast("string"),
            "fetched_at": sf.lit(datetime(2026, 12, 16, tzinfo=UTC)),
        }
    )
    manifest = manifest.unionByName(fixed)

    results = BronzeQualityChecker.results(
        files=edgar, manifest=manifest, fsds=fsds_rows(spark=spark, root=landing.root)
    )

    assert failed(results=results) == {
        # The two extra files have no upload record.
        "file_without_manifest_record": 2,
        "file_hash_mismatch": 1,
        "content_not_utf8": 1,
        "path_outside_layout": 1,
        "manifest_unexpected_fields": 1,
        # paths[0] was dropped from Bronze.
        "uploaded_file_not_loaded": 1,
        "latest_download_failed": len(unfrozen_history_files()) - 1,
    }


def test_an_unreadable_download_fails_until_a_readable_one(
    spark: SparkSession, landing: Landing
) -> None:
    manifest = manifest_rows(spark=spark, root=landing.root)
    url = manifest.where(sf.col("status") == "uploaded").take(1)[0]["source_url"]
    one_url = manifest.where(sf.col("source_url") == url)
    # The run that uploaded it could not read it: a failed row at the same time.
    unreadable = one_url.withColumns(
        {
            "status": sf.lit("failed"),
            "path": sf.lit(None).cast("string"),
            "error": sf.lit("SecResponseError: not a submissions document"),
        }
    )
    readable = one_url.withColumns(
        {
            "ingest_run_id": sf.lit("zz-later"),
            "status": sf.lit("unchanged"),
            "path": sf.lit(None).cast("string"),
            "fetched_at": sf.lit(datetime(2026, 12, 16, tzinfo=UTC)),
        }
    )

    def failing(*, rows: DataFrame) -> int:
        latest = BronzeQualityChecker.latest_downloads(manifest=rows)
        return QualityRunner.count(rows=latest, rules=DOWNLOAD_RULES)[0].failed_count

    assert failing(rows=one_url.unionByName(unreadable)) == 1
    assert failing(rows=unreadable.unionByName(one_url)) == 1
    assert failing(rows=one_url.unionByName(unreadable).unionByName(readable)) == 0


def test_run_records_the_results_and_logs_failing_rules(
    spark: SparkSession,
    landing: Landing,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    schema = "bronze_checks"
    spark.sql(f"CREATE DATABASE IF NOT EXISTS {schema}")
    config = BronzeConfig.model_construct(
        catalog="spark_catalog",
        bronze_schema=schema,
        ops_schema=schema,
        landing_root=str(landing.root),
        checkpoint_root=str(tmp_path),
        run_id="run-7",
    )
    edgar = edgar_rows(spark=spark, root=landing.root)

    def save(*, rows: DataFrame, table: str) -> None:
        rows.write.mode("overwrite").saveAsTable(table)

    save(
        rows=edgar.where(sf.col("dataset") == "companyfacts"),
        table=config.companyfacts.table,
    )
    save(
        rows=edgar.where(sf.col("dataset") != "companyfacts"),
        table=config.submissions.table,
    )
    save(
        rows=manifest_rows(spark=spark, root=landing.root), table=config.manifest.table
    )
    loader = FinancialStatementsLoader(spark=spark, config=config)
    assert loader.load() > 0
    # Each quarter is loaded once.
    assert loader.load() == 0
    caplog.set_level(logging.WARNING)

    results = BronzeQualityChecker(spark=spark, config=config).run()

    recorded = spark.table(config.dq_results).where(sf.col("run_id") == "run-7")
    assert recorded.count() == len(results) == 7
    assert {r["layer"] for r in recorded.collect()} == {"bronze"}
    warnings = [r.getMessage() for r in caplog.records if r.levelno == logging.WARNING]
    assert len(warnings) == 1
    assert warnings[0].startswith("latest_download_failed: ")
    assert "-submissions-" in warnings[0]
