import json
from datetime import UTC, date, datetime
from pathlib import Path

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
    ECB_FIXTURES,
    ECB_RUN,
    ESEF_FIXTURES,
    ESEF_RUN,
    FIXTURES,
    RUN,
    Landing,
    column_types,
    created_table,
    ecb_rows,
    edgar_rows,
    esef_rows,
    manifest_rows,
    unfrozen_history_files,
)
from xbrl_lakehouse.bronze.schemas import BronzeConfig
from xbrl_lakehouse.bronze.service import BronzeLoader
from xbrl_lakehouse.bronze.tables import (
    ECB_EXR,
    EDGAR_COMPANYFACTS,
    EDGAR_SUBMISSIONS,
    ESEF_INDEX,
    ESEF_XBRL_JSON,
    INGEST_MANIFEST,
)
from xbrl_lakehouse.ingest.schemas import IngestRun

# Every fixture lands, except the history files the fixtures do not include.
FIXTURE_FILES = sorted(p.name for p in FIXTURES.glob("*.json"))
# Data sets quarters: in the manifest, but loaded by FinancialStatementsLoader.
QUARTERS = len(list(FIXTURES.glob("fsds_*.zip")))


def test_transforms_write_exactly_the_table_columns(
    spark: SparkSession, landing: Landing
) -> None:
    files = column_types(schema=edgar_rows(spark=spark, root=landing.root).schema)
    manifest = column_types(schema=manifest_rows(spark=spark, root=landing.root).schema)

    assert files == column_types(
        schema=created_table(spark=spark, table=EDGAR_COMPANYFACTS)
    )
    assert files == column_types(
        schema=created_table(spark=spark, table=EDGAR_SUBMISSIONS)
    )
    assert manifest == column_types(
        schema=created_table(spark=spark, table=INGEST_MANIFEST)
    )


def test_every_landed_file_is_one_row_with_its_layout_parts(
    spark: SparkSession, landing: Landing
) -> None:
    rows = edgar_rows(spark=spark, root=landing.root).collect()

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
    for row in edgar_rows(spark=spark, root=landing.root).collect():
        original = (FIXTURES / Path(row.file_path).name).read_bytes()
        assert row.content == original.decode("utf-8")
        assert row.size_bytes == len(original)
        assert json.loads(row.content)


def test_spark_hash_and_path_match_the_manifest(
    spark: SparkSession, landing: Landing
) -> None:
    """Bronze rows join to ops.ingest_manifest on path, with the same SHA-256 the
    downloader computed."""
    files = edgar_rows(spark=spark, root=landing.root).alias("f")
    manifest = manifest_rows(spark=spark, root=landing.root).alias("m")

    joined = files.join(manifest, sf.col("f.file_path") == sf.col("m.path"), "left")
    rows = joined.select("f.file_path", "f.sha256", "m.sha256", "m.dataset").collect()

    assert len(rows) == len(FIXTURE_FILES)
    for file_path, bronze_sha, manifest_sha, dataset in rows:
        assert manifest_sha is not None, f"{file_path} has no manifest record"
        assert bronze_sha == manifest_sha
        assert Path(file_path).name.startswith(f"{dataset}_")


def test_manifest_rows_are_typed(spark: SparkSession, landing: Landing) -> None:
    rows = manifest_rows(spark=spark, root=landing.root).collect()
    uploaded = [r for r in rows if r.status == "uploaded"]
    failed = [r for r in rows if r.status == "failed"]

    assert len(uploaded) == len(FIXTURE_FILES) + QUARTERS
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

    rows = {
        Path(r.file_path).name: r
        for r in edgar_rows(spark=spark, root=tmp_path).collect()
    }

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


# The ESEF reports the fixture downloader keeps, one per company and year.
ESEF_REPORTS = sorted(p.name for p in ESEF_FIXTURES.glob("xbrl_json_*.json"))
ESEF_INDEXES = sorted(p.name for p in ESEF_FIXTURES.glob("index_*.json"))


def test_esef_transform_writes_exactly_the_table_columns(
    spark: SparkSession, esef_landing: Landing
) -> None:
    files = column_types(schema=esef_rows(spark=spark, root=esef_landing.root).schema)

    assert files == column_types(schema=created_table(spark=spark, table=ESEF_INDEX))
    assert files == column_types(
        schema=created_table(spark=spark, table=ESEF_XBRL_JSON)
    )


def test_every_landed_esef_file_is_one_row_with_its_entity(
    spark: SparkSession, esef_landing: Landing
) -> None:
    rows = esef_rows(spark=spark, root=esef_landing.root).collect()

    by_name = {Path(r.file_path).name: r for r in rows}
    assert sorted(by_name) == sorted(ESEF_INDEXES + ESEF_REPORTS)
    assert {r.ingest_run_id for r in rows} == {ESEF_RUN.run_id}
    index = by_name["index_filings-2025.json"]
    assert (index.dataset, index.entity_id) == ("index", "all")
    kone = by_name["xbrl_json_2138001CNF45JP5XZK38-2025-12-31-ESEF-FI-0.json"]
    assert (kone.dataset, kone.entity_id) == ("xbrl_json", "2138001CNF45JP5XZK38")
    for row in rows:
        original = (ESEF_FIXTURES / Path(row.file_path).name).read_bytes()
        assert row.content == original.decode("utf-8")


def test_esef_rows_match_their_manifest_records(
    spark: SparkSession, esef_landing: Landing
) -> None:
    files = esef_rows(spark=spark, root=esef_landing.root).alias("f")
    manifest = manifest_rows(spark=spark, root=esef_landing.root).alias("m")

    rows = (
        files.join(manifest, sf.col("f.file_path") == sf.col("m.path"), "left")
        .select("f.file_path", "f.sha256", "m.sha256", "f.entity_id", "m.entity_id")
        .collect()
    )

    assert len(rows) == len(ESEF_INDEXES) + len(ESEF_REPORTS)
    for file_path, bronze_sha, manifest_sha, bronze_entity, manifest_entity in rows:
        assert bronze_sha == manifest_sha, file_path
        assert bronze_entity == manifest_entity, file_path
    # Interim reports are in the index but never downloaded; years without an
    # index file are not failures.
    statuses = {
        r.status for r in manifest_rows(spark=spark, root=esef_landing.root).collect()
    }
    assert statuses == {"uploaded"}


ECB_FILES = sorted(p.name for p in ECB_FIXTURES.glob("exr_*.csv"))


def test_ecb_transform_writes_exactly_the_table_columns(
    spark: SparkSession, ecb_landing: Landing
) -> None:
    files = column_types(schema=ecb_rows(spark=spark, root=ecb_landing.root).schema)

    assert files == column_types(schema=created_table(spark=spark, table=ECB_EXR))


def test_every_landed_ecb_file_is_one_row_for_all_entities(
    spark: SparkSession, ecb_landing: Landing
) -> None:
    rows = ecb_rows(spark=spark, root=ecb_landing.root).collect()

    assert sorted(Path(r.file_path).name for r in rows) == ECB_FILES
    for row in rows:
        assert (row.dataset, row.entity_id) == ("exr", "all")
        assert row.ingest_run_id == ECB_RUN.run_id
        original = (ECB_FIXTURES / Path(row.file_path).name).read_bytes()
        assert row.content == original.decode("utf-8")
    manifest = manifest_rows(spark=spark, root=ecb_landing.root).collect()
    assert {(r.path, r.sha256) for r in manifest} == {
        (r.file_path, r.sha256) for r in rows
    }


def test_an_ecb_file_outside_the_layout_has_no_entity(
    spark: SparkSession, tmp_path: Path
) -> None:
    (tmp_path / "ecb").mkdir()
    (tmp_path / "ecb" / "rates.csv").write_text("KEY\n")

    raw = spark.read.format("binaryFile").load(str(tmp_path / "ecb" / "*.csv"))
    row = BronzeLoader.ecb_files(raw=raw).collect()[0]

    assert (row.dataset, row.entity_id, row.ingest_run_id) == (None, None, None)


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
        self, *, path: str, file_format: str, schema: StructType | None
    ) -> DataFrame:
        reader = self._spark.readStream.format(file_format)
        return reader.schema(schema or self.BINARY_FILE_SCHEMA).load(path)


def test_each_file_loads_once(spark: SparkSession, tmp_path: Path) -> None:
    landing = Landing(root=tmp_path / "landing")
    spark.sql("CREATE DATABASE IF NOT EXISTS bronze_once")
    spark.sql("CREATE DATABASE IF NOT EXISTS ops_once")
    config = BronzeConfig.model_construct(
        catalog="spark_catalog",
        bronze_schema="bronze_once",
        ops_schema="ops_once",
        landing_root=str(landing.root),
        checkpoint_root=str(tmp_path / "checkpoints"),
        run_id="123",
    )
    loader = LocalBronzeLoader(spark=spark, config=config)
    files = len(FIXTURE_FILES)
    failed = len(unfrozen_history_files())
    downloads = files + QUARTERS + failed
    companyfacts = sum(1 for f in FIXTURE_FILES if f.startswith("companyfacts_"))

    esef = len(ESEF_INDEXES) + len(ESEF_REPORTS)
    ecb = len(ECB_FILES)

    def table_rows() -> dict[str, int]:
        return {s.name: spark.table(s.table).count() for s in config.streams}

    landing.ingest(run=RUN)
    landing.ingest_esef(run=ESEF_RUN)
    landing.ingest_ecb(run=ECB_RUN)
    first = loader.load().rows
    after_first = table_rows()
    second = loader.load().rows
    after_second = table_rows()
    # Same content again: the downloaders write only manifests of unchanged files.
    later = IngestRun(
        run_id="20261215T090000Z-fixture2",
        started_at=datetime(2026, 12, 15, 9, 0, tzinfo=UTC),
    )
    landing.ingest(run=later)
    landing.ingest_esef(
        run=IngestRun(
            run_id="20261215T090500Z-esef2",
            started_at=datetime(2026, 12, 15, 9, 5, tzinfo=UTC),
        )
    )
    landing.ingest_ecb(
        run=IngestRun(
            run_id="20261215T091000Z-ecb2",
            started_at=datetime(2026, 12, 15, 9, 10, tzinfo=UTC),
        )
    )
    third = loader.load().rows
    after_third = table_rows()

    assert first == {
        "ingest_manifest": downloads + esef + ecb,
        "edgar_companyfacts": companyfacts,
        "edgar_submissions": files - companyfacts,
        "esef_index": len(ESEF_INDEXES),
        "esef_xbrl_json": len(ESEF_REPORTS),
        "ecb_exr": ecb,
    }
    # The counts the loader reports are the rows the tables gained.
    assert after_first == first
    assert second == dict.fromkeys(first, 0)
    assert after_second == after_first
    # The ECB years were fetched after they ended: final, not asked for again,
    # so the ECB run records nothing and writes no manifest.
    assert third == {
        "ingest_manifest": downloads + esef,
        "edgar_companyfacts": 0,
        "edgar_submissions": 0,
        "esef_index": 0,
        "esef_xbrl_json": 0,
        "ecb_exr": 0,
    }
    assert after_third == {
        "ingest_manifest": 2 * (downloads + esef) + ecb,
        "edgar_companyfacts": companyfacts,
        "edgar_submissions": files - companyfacts,
        "esef_index": len(ESEF_INDEXES),
        "esef_xbrl_json": len(ESEF_REPORTS),
        "ecb_exr": ecb,
    }
    edgar = spark.table(config.companyfacts.table).union(
        spark.table(config.submissions.table)
    )
    assert edgar.select("file_path").distinct().count() == files
    statuses = spark.table(config.manifest.table).groupBy("status").count().collect()
    assert {r["status"]: r["count"] for r in statuses} == {
        "uploaded": files + QUARTERS + esef + ecb,
        "unchanged": files + QUARTERS + esef,
        "failed": 2 * failed,
    }
