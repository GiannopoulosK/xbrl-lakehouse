import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest
from pyspark.sql import DataFrame, SparkSession, functions as sf

from tests.spark.conftest import (
    FIXTURES,
    RUN,
    column_types,
    created_table,
    edgar_rows,
    silver_config,
)
from xbrl_lakehouse.bronze.service import BronzeLoader
from xbrl_lakehouse.silver.parsers import SubmissionsParser
from xbrl_lakehouse.silver.schemas import SilverStream
from xbrl_lakehouse.silver.service import SilverLoader
from xbrl_lakehouse.silver.tables import ENTITIES, FILINGS, SilverTable

GOPRO = "0001500435"
GOPRO_10KA = "0001500435-26-000068"
GOPRO_10K = "0001500435-26-000006"
WMT_HISTORY = "submissions_history_CIK0000104169-submissions-001.json"


def load(*, name: str) -> Any:
    return json.loads((FIXTURES / name).read_text())


def fixture_filing_count() -> int:
    count = 0
    for path in FIXTURES.glob("submissions_*.json"):
        document = json.loads(path.read_text())
        arrays = document["filings"]["recent"] if "filings" in document else document
        count += len(arrays["accessionNumber"])
    return count


@pytest.mark.parametrize("table", [FILINGS, ENTITIES])
def test_ddl_comments_every_column_and_keeps_keys_non_null(
    spark: SparkSession, table: SilverTable
) -> None:
    schema = created_table(spark=spark, table=table)

    assert all(f.metadata.get("comment") for f in schema.fields)
    assert all(not schema[c].nullable for c in table.key)


def test_transforms_write_exactly_the_table_columns(
    spark: SparkSession, bronze_submissions: DataFrame
) -> None:
    for table, rows in (
        (
            FILINGS,
            SubmissionsParser.filings(bronze=bronze_submissions, pipeline_version=1),
        ),
        (
            ENTITIES,
            SubmissionsParser.entities(bronze=bronze_submissions, pipeline_version=1),
        ),
    ):
        schema = created_table(spark=spark, table=table)
        written = table.written_columns(columns=schema.fieldNames())

        expected = [(n, t) for n, t in column_types(schema=schema) if n in written]
        assert column_types(schema=rows.schema) == expected


def test_every_listed_filing_becomes_a_row(bronze_submissions: DataFrame) -> None:
    filings = SubmissionsParser.filings(bronze=bronze_submissions, pipeline_version=1)

    assert filings.count() == fixture_filing_count()
    history = load(name=WMT_HISTORY)["accessionNumber"]
    from_history = filings.where(sf.col("source_file_path").endswith(WMT_HISTORY))
    assert sorted(r.accession_number for r in from_history.collect()) == sorted(history)


def test_filing_fields_are_typed_and_cleaned(bronze_submissions: DataFrame) -> None:
    filings = SubmissionsParser.filings(bronze=bronze_submissions, pipeline_version=1)

    row = filings.where(sf.col("accession_number") == GOPRO_10KA).first()

    assert row is not None
    assert (row.entity_id, row.form_type, row.base_form, row.is_amendment) == (
        GOPRO,
        "10-K/A",
        "10-K",
        True,
    )
    assert row.filing_date == date(2026, 10, 19)
    assert row.report_date == date(2025, 12, 31)
    # PySpark returns timestamps in the machine's local time zone.
    assert row.acceptance_at.astimezone(UTC) == datetime(
        2026, 10, 19, 12, 50, 36, tzinfo=UTC
    )
    assert row.items is None
    assert row.is_xbrl and row.is_inline_xbrl
    assert row.filing_url == (
        "https://www.sec.gov/Archives/edgar/data/1500435/"
        "000150043526000068/0001500435-26-000068-index.htm"
    )
    assert row.ingest_run_id == RUN.run_id
    assert row.pipeline_version == 1


def test_a_missing_or_mistyped_field_loses_only_that_value(
    spark: SparkSession, tmp_path: Path
) -> None:
    document = load(name=f"submissions_CIK{GOPRO}.json")
    recent = document["filings"]["recent"]
    del recent["act"]
    index = recent["accessionNumber"].index(GOPRO_10KA)
    recent["size"][index] = "x"
    recent["isXBRL"][index] = "yes"
    path = tmp_path / "edgar/2026-12-20/20261220T090000Z-later/"
    path.mkdir(parents=True)
    (path / f"submissions_CIK{GOPRO}.json").write_text(json.dumps(document))

    filings = SubmissionsParser.filings(
        bronze=edgar_rows(spark=spark, root=tmp_path), pipeline_version=1
    ).collect()

    # Before, one null array (a missing field, or one element of the wrong type)
    # made arrays_zip null and dropped every filing of the file.
    assert len(filings) == len(recent["accessionNumber"])
    assert all(r.act is None for r in filings)
    damaged = next(r for r in filings if r.accession_number == GOPRO_10KA)
    assert (damaged.size_bytes, damaged.is_xbrl) == (None, False)
    assert damaged.form_type == "10-K/A"
    others = [r for r in filings if r.accession_number != GOPRO_10KA]
    assert all(isinstance(r.size_bytes, int) for r in others)


def test_entities_come_from_main_files_only(bronze_submissions: DataFrame) -> None:
    rows = {
        r.entity_id: r
        for r in SubmissionsParser.entities(
            bronze=bronze_submissions, pipeline_version=1
        ).collect()
    }

    assert sorted(rows) == [
        "0000034088",
        "0000104169",
        "0000320193",
        "0000773840",
        GOPRO,
    ]
    assert rows["0000104169"].fiscal_year_end == "0131"
    assert rows["0000320193"].fiscal_year_end == "0925"
    gopro = rows[GOPRO]
    assert gopro.name == "GoPro, Inc."
    assert gopro.filer_category == "Accelerated filer, Smaller reporting company"
    assert gopro.country == "US"
    assert gopro.tickers == ["GPRO"]
    assert gopro.former_names[0].name == "Woodman Labs, Inc."
    assert gopro.former_names[0].from_date == date(2010, 9, 22)
    # EDGAR lists no ticker for Exxon Mobil.
    assert rows["0000034088"].tickers == []


def test_one_per_key_keeps_the_row_from_the_newest_run(spark: SparkSession) -> None:
    rows = spark.createDataFrame(
        [
            (1, "1", "a", "20261214T000000Z-1", "/old", "old"),
            (1, "1", "a", "20261215T000000Z-2", "/new", "new"),
            (1, "1", "b", "20261214T000000Z-1", "/old", "only"),
        ],
        "pipeline_version int, entity_id string, accession_number string,"
        " ingest_run_id string, source_file_path string, form_type string",
    )

    kept = FILINGS.one_per_key(rows=rows).collect()

    assert sorted((r.accession_number, r.form_type) for r in kept) == [
        ("a", "new"),
        ("b", "only"),
    ]


def amendment_rows(*, spark: SparkSession, rows: list[tuple[Any, ...]]) -> DataFrame:
    return spark.createDataFrame(
        [(1, "1", *row) for row in rows],
        "pipeline_version int, entity_id string, accession_number string,"
        " form_type string, base_form string, is_amendment boolean,"
        " report_date date, filing_date date",
    )


def test_amendment_links_the_latest_earlier_original(spark: SparkSession) -> None:
    fy = date(2025, 12, 31)
    filings = amendment_rows(
        spark=spark,
        rows=[
            ("k1", "10-K", "10-K", False, fy, date(2026, 2, 1)),
            ("k2", "10-K", "10-K", False, fy, date(2026, 3, 1)),
            ("ka", "10-K/A", "10-K", True, fy, date(2026, 4, 1)),
            ("k3", "10-K", "10-K", False, fy, date(2026, 5, 1)),
            ("q1", "10-Q", "10-Q", False, fy, date(2026, 2, 1)),
            ("f1", "4", "4", False, fy, date(2026, 2, 1)),
            ("fa", "4/A", "4", True, fy, date(2026, 4, 1)),
            ("qa", "10-Q/A", "10-Q", True, date(2025, 9, 30), date(2026, 4, 1)),
        ],
    )

    links = {
        r.accession_number: r.amends_accession
        for r in SubmissionsParser.amendment_links(filings=filings).collect()
    }

    assert links == {
        "k1": None,
        "k2": None,
        "ka": "k2",  # not k3, filed after the amendment; not q1, another form
        "k3": None,
        "q1": None,
        "f1": None,
        "fa": None,  # Form 4 is not a periodic report
        "qa": None,  # no 10-Q for that period
    }


def changed_gopro_file(*, spark: SparkSession, tmp_path: Path) -> DataFrame:
    """A later download of GoPro's submissions: one new filing, and one
    filing whose description changed."""
    document = load(name=f"submissions_CIK{GOPRO}.json")
    recent = document["filings"]["recent"]
    index = recent["accessionNumber"].index(GOPRO_10KA)
    recent["primaryDocDescription"][index] = "10-K/A, revised"
    for field, values in recent.items():
        values.insert(0, values[index] if field != "accessionNumber" else None)
    recent["accessionNumber"][0] = "0001500435-26-999999"
    recent["form"][0] = "8-K"
    path = tmp_path / "edgar/2026-12-20/20261220T090000Z-later/"
    path.mkdir(parents=True)
    (path / f"submissions_CIK{GOPRO}.json").write_text(json.dumps(document))
    raw = spark.read.format("binaryFile").load(str(path / "*.json"))
    return BronzeLoader.edgar_files(raw=raw)


def test_loader_merges_new_rows_once_and_newer_changes(
    spark: SparkSession, tmp_path: Path, bronze_submissions: DataFrame
) -> None:
    config = silver_config(
        spark=spark,
        tmp_path=tmp_path,
        stream=SilverStream.SUBMISSIONS,
        bronze=bronze_submissions,
    )
    loader = SilverLoader(spark=spark, config=config)
    filings = fixture_filing_count()

    first = loader.load(stream=SilverStream.SUBMISSIONS)
    second = loader.load(stream=SilverStream.SUBMISSIONS)
    changed_gopro_file(spark=spark, tmp_path=tmp_path).write.mode("append").saveAsTable(
        config.bronze_table(stream=SilverStream.SUBMISSIONS)
    )
    third = loader.load(stream=SilverStream.SUBMISSIONS)

    assert first.inserted == {"filings": filings, "entities": 5}
    assert first.updated == {"filings": 0, "entities": 0}
    assert first.amendments_linked >= 1
    assert second.inserted == second.updated == {"filings": 0, "entities": 0}
    assert second.amendments_linked == 0
    assert third.inserted == {"filings": 1, "entities": 0}
    assert third.updated == {"filings": 1, "entities": 0}
    assert third.rows == {"filings": filings + 1, "entities": 5}

    table = spark.table(config.table(table=FILINGS))
    amendment = table.where(sf.col("accession_number") == GOPRO_10KA).first()
    assert amendment is not None
    assert amendment.amends_accession == GOPRO_10K
    assert amendment.primary_doc_description == "10-K/A, revised"
    assert "20261220T090000Z-later" in amendment.source_file_path
    unchanged = table.where(sf.col("accession_number") == GOPRO_10K).first()
    assert unchanged is not None
    assert unchanged.ingest_run_id == RUN.run_id


def test_replaying_a_batch_changes_nothing(
    spark: SparkSession, tmp_path: Path, bronze_submissions: DataFrame
) -> None:
    """A batch that runs again after a failure, as the stream may do."""
    config = silver_config(
        spark=spark,
        tmp_path=tmp_path,
        stream=SilverStream.SUBMISSIONS,
        bronze=bronze_submissions,
    )
    loader = SilverLoader(spark=spark, config=config)
    loader.load(stream=SilverStream.SUBMISSIONS)
    versions = {
        t: loader.table_version(table=config.table(table=t))
        for t in (FILINGS, ENTITIES)
    }

    # As foreachBatch calls it: the batch and its ID by position.
    SilverLoader.merge_batch(
        bronze_submissions, 0, config=config, stream=SilverStream.SUBMISSIONS
    )

    for table, version in versions.items():
        assert loader.merged_rows(table=config.table(table=table), since=version) == (
            0,
            0,
        )
