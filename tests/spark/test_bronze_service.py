import json
from datetime import UTC, date, datetime
from pathlib import Path

import pytest
from pyspark.sql import DataFrame, SparkSession, functions as sf
from pyspark.sql.types import (
    BinaryType,
    LongType,
    StringType,
    StructField,
    StructType,
    TimestampType,
)

from tests.spark.conftest import (
    FIXTURES,
    RUN,
    Landing,
    column_types,
    created_table,
    unfrozen_history_files,
)
from xbrl_lakehouse.bronze.schemas import BronzeConfig
from xbrl_lakehouse.bronze.service import BronzeLoader
from xbrl_lakehouse.bronze.spark_schemas import MANIFEST_SCHEMA
from xbrl_lakehouse.bronze.tables import (
    EDGAR_COMPANYFACTS,
    EDGAR_SUBMISSIONS,
    INGEST_MANIFEST,
)
from xbrl_lakehouse.common.tables import TableDefinition
from xbrl_lakehouse.ingest.schemas import IngestRun

# Every fixture lands, except the history files the fixtures do not include.
FIXTURE_FILES = sorted(p.name for p in FIXTURES.glob("*.json"))


def edgar_rows(spark: SparkSession, root: Path) -> DataFrame:
    raw = spark.read.format("binaryFile").load(str(root / "edgar/*/*/*.json"))
    return BronzeLoader.edgar_files(raw)


def manifest_rows(spark: SparkSession, root: Path) -> DataFrame:
    raw = spark.read.schema(MANIFEST_SCHEMA).json(str(root / "manifests/*/*.jsonl"))
    return BronzeLoader.manifest(raw)


@pytest.mark.parametrize(
    "table", [EDGAR_COMPANYFACTS, EDGAR_SUBMISSIONS, INGEST_MANIFEST]
)
def test_ddl_comments_every_column(spark: SparkSession, table: TableDefinition) -> None:
    schema = created_table(spark, table)

    assert all(f.metadata.get("comment") for f in schema.fields)


def test_transforms_write_exactly_the_table_columns(
    spark: SparkSession, landing: Landing
) -> None:
    files = column_types(edgar_rows(spark, landing.root).schema)
    manifest = column_types(manifest_rows(spark, landing.root).schema)

    assert files == column_types(created_table(spark, EDGAR_COMPANYFACTS))
    assert files == column_types(created_table(spark, EDGAR_SUBMISSIONS))
    assert manifest == column_types(created_table(spark, INGEST_MANIFEST))


def test_every_landed_file_is_one_row_with_its_layout_parts(
    spark: SparkSession, landing: Landing
) -> None:
    rows = edgar_rows(spark, landing.root).collect()

    landed = sorted(Path(r.file_path).name for r in rows)
    assert landed == FIXTURE_FILES
    assert {r.ingest_run_id for r in rows} == {RUN.run_id}
    assert {r.ingest_date for r in rows} == {date(2026, 12, 14)}
    by_name = {Path(r.file_path).name: r for r in rows}
    history = by_name["submissions_history_CIK0000104169-submissions-001.json"]
    assert (history.dataset, history.entity_id) == ("submissions_history", "0000104169")
    facts = by_name["companyfacts_CIK0000320193.json"]
    assert (facts.dataset, facts.entity_id) == ("companyfacts", "0000320193")


def test_content_is_the_file_text_unchanged(
    spark: SparkSession, landing: Landing
) -> None:
    for row in edgar_rows(spark, landing.root).collect():
        original = (FIXTURES / Path(row.file_path).name).read_bytes()
        assert row.content == original.decode("utf-8")
        assert row.size_bytes == len(original)
        assert json.loads(row.content)


def test_spark_hash_and_path_match_the_manifest(
    spark: SparkSession, landing: Landing
) -> None:
    """Bronze rows join to ops.ingest_manifest on path, with the same SHA-256 the
    downloader computed."""
    files = edgar_rows(spark, landing.root).alias("f")
    manifest = manifest_rows(spark, landing.root).alias("m")

    joined = files.join(manifest, sf.col("f.file_path") == sf.col("m.path"), "left")
    rows = joined.select("f.file_path", "f.sha256", "m.sha256", "m.dataset").collect()

    assert len(rows) == len(FIXTURE_FILES)
    for file_path, bronze_sha, manifest_sha, dataset in rows:
        assert manifest_sha is not None, f"{file_path} has no manifest record"
        assert bronze_sha == manifest_sha
        assert Path(file_path).name.startswith(f"{dataset}_")


def test_manifest_rows_are_typed(spark: SparkSession, landing: Landing) -> None:
    rows = manifest_rows(spark, landing.root).collect()
    uploaded = [r for r in rows if r.status == "uploaded"]
    failed = [r for r in rows if r.status == "failed"]

    assert len(uploaded) == len(FIXTURE_FILES)
    assert len(failed) == len(unfrozen_history_files()) > 0
    assert len(rows) == len(uploaded) + len(failed)
    assert all(r.error is None and r.sha256 is not None for r in uploaded)
    assert all(r.error and r.path is None and r.sha256 is None for r in failed)
    assert {r.dataset for r in failed} == {"submissions_history"}
    assert all(r.fetched_at is not None for r in rows)
    assert all(r[BronzeLoader.RESCUED_COLUMN] is None for r in rows)
    assert {Path(r.manifest_path).name for r in rows} == {f"{RUN.run_id}.jsonl"}


def test_unexpected_files_are_kept_with_null_parts(
    spark: SparkSession, tmp_path: Path
) -> None:
    run_dir = tmp_path / "edgar" / "2026-12-14" / "run1"
    run_dir.mkdir(parents=True)
    (run_dir / "notes_whatever.json").write_bytes(b"{}")
    (run_dir / "companyfacts_CIK0000320193.json").write_bytes(b'{"x": "\xff"}')

    rows = {Path(r.file_path).name: r for r in edgar_rows(spark, tmp_path).collect()}

    unknown = rows["notes_whatever.json"]
    assert (unknown.dataset, unknown.entity_id, unknown.ingest_date) == (
        None,
        None,
        None,
    )
    assert unknown.content == "{}"
    invalid = rows["companyfacts_CIK0000320193.json"]
    assert invalid.content is None
    assert invalid.sha256 is not None
    assert invalid.dataset == "companyfacts"


class LocalBronzeLoader(BronzeLoader):
    """BronzeLoader with Spark's own file source instead of Auto Loader, which
    exists only on Databricks. The rest of the stream (transform, checkpoint,
    availableNow, table) is the same."""

    # Auto Loader knows this schema. Spark's file source must be told.
    BINARY_FILE_SCHEMA = StructType(
        [
            StructField("path", StringType()),
            StructField("modificationTime", TimestampType()),
            StructField("length", LongType()),
            StructField("content", BinaryType()),
        ]
    )

    def _read(
        self, path: str, file_format: str, schema: StructType | None
    ) -> DataFrame:
        reader = self._spark.readStream.format(file_format)
        return reader.schema(schema or self.BINARY_FILE_SCHEMA).load(path)


def test_each_file_loads_once(spark: SparkSession, tmp_path: Path) -> None:
    landing = Landing(tmp_path / "landing")
    spark.sql("CREATE DATABASE IF NOT EXISTS bronze_once")
    spark.sql("CREATE DATABASE IF NOT EXISTS ops_once")
    config = BronzeConfig.model_construct(
        catalog="spark_catalog",
        bronze_schema="bronze_once",
        ops_schema="ops_once",
        landing_root=str(landing.root),
        checkpoint_root=str(tmp_path / "checkpoints"),
    )
    loader = LocalBronzeLoader(spark, config)
    files = len(FIXTURE_FILES)
    failed = len(unfrozen_history_files())
    companyfacts = sum(1 for f in FIXTURE_FILES if f.startswith("companyfacts_"))

    streams = (config.manifest, config.companyfacts, config.submissions)

    def table_rows() -> dict[str, int]:
        return {s.name: spark.table(s.table).count() for s in streams}

    landing.ingest(RUN)
    first = loader.load().rows
    after_first = table_rows()
    second = loader.load().rows
    after_second = table_rows()
    # Same content again: the downloader writes only a manifest of unchanged files.
    later = IngestRun(
        run_id="20261215T090000Z-fixture2",
        started_at=datetime(2026, 12, 15, 9, 0, tzinfo=UTC),
    )
    landing.ingest(later)
    third = loader.load().rows
    after_third = table_rows()

    assert first == {
        "ingest_manifest": files + failed,
        "edgar_companyfacts": companyfacts,
        "edgar_submissions": files - companyfacts,
    }
    # The counts the loader reports are the rows the tables gained.
    assert after_first == first
    assert second == dict.fromkeys(first, 0)
    assert after_second == after_first
    assert third == {
        "ingest_manifest": files + failed,
        "edgar_companyfacts": 0,
        "edgar_submissions": 0,
    }
    assert after_third == {
        "ingest_manifest": 2 * (files + failed),
        "edgar_companyfacts": companyfacts,
        "edgar_submissions": files - companyfacts,
    }
    edgar = spark.table(config.companyfacts.table).union(
        spark.table(config.submissions.table)
    )
    assert edgar.select("file_path").distinct().count() == files
    statuses = spark.table(config.manifest.table).groupBy("status").count().collect()
    assert {r["status"]: r["count"] for r in statuses} == {
        "uploaded": files,
        "unchanged": files,
        "failed": 2 * failed,
    }
