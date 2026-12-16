import hashlib
import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from pyspark.sql import DataFrame, Row, SparkSession, functions as sf

from tests.spark.conftest import (
    FIXTURES,
    column_types,
    created_table,
    edgar_rows,
    silver_config,
)
from xbrl_lakehouse.bronze.service import BronzeLoader
from xbrl_lakehouse.silver.parsers import FactsParser
from xbrl_lakehouse.silver.schemas import SilverStream
from xbrl_lakehouse.silver.service import SilverLoader
from xbrl_lakehouse.silver.tables import FACTS

APPLE = "0000320193"
GOPRO = "0001500435"


def fixture_fact_count(*, cik: str = "*") -> int:
    count = 0
    for path in FIXTURES.glob(f"companyfacts_CIK{cik}.json"):
        for concepts in json.loads(path.read_text())["facts"].values():
            for concept in concepts.values():
                count += sum(len(facts) for facts in concept["units"].values())
    return count


def facts_of(*, bronze: DataFrame) -> DataFrame:
    return FactsParser.facts(bronze=bronze, pipeline_version=1)


def test_transform_writes_exactly_the_table_columns(
    spark: SparkSession, bronze_companyfacts: DataFrame
) -> None:
    schema = created_table(spark=spark, table=FACTS)

    assert column_types(
        schema=facts_of(bronze=bronze_companyfacts).schema
    ) == column_types(schema=schema)


def test_every_fact_becomes_one_row_with_a_unique_key(
    bronze_companyfacts: DataFrame,
) -> None:
    facts = facts_of(bronze=bronze_companyfacts)

    assert facts.count() == fixture_fact_count()
    assert facts.select("fact_key").distinct().count() == fixture_fact_count()


def test_a_value_repeated_in_later_filings_is_one_row_per_filing(
    bronze_companyfacts: DataFrame,
) -> None:
    rows = (
        facts_of(bronze=bronze_companyfacts)
        .where(
            (sf.col("entity_id") == APPLE)
            & (sf.col("concept") == "NetIncomeLoss")
            & (sf.col("period_end") == "2024-09-28")
            & (sf.col("period_start") == "2023-10-01")
        )
        .orderBy("filed_date")
        .collect()
    )

    assert [r.accession_number for r in rows] == [
        "0000320193-24-000123",
        "0000320193-25-000079",
        "0000320193-26-000026",
    ]
    assert {r.value for r in rows} == {Decimal("93736000000")}
    assert {(r.taxonomy, r.unit, r.period_type) for r in rows} == {
        ("us-gaap", "USD", "duration")
    }
    # EDGAR's fy is the filing's fiscal year, kept as reported.
    assert [r.fiscal_year for r in rows] == [2024, 2025, 2026]
    assert rows[0].concept_label == "Net Income (Loss) Attributable to Parent"
    assert rows[-1].frame == "CY2024"


@pytest.mark.parametrize("partial_results", ["true", "false"])
def test_a_value_that_does_not_parse_nulls_only_itself(
    spark: SparkSession, tmp_path: Path, partial_results: str
) -> None:
    document = json.loads((FIXTURES / f"companyfacts_CIK{APPLE}.json").read_text())
    facts = document["facts"]["us-gaap"]["NetIncomeLoss"]["units"]["USD"]
    facts[0]["val"] = "x"
    facts[1]["val"] = 1e40  # too large for DECIMAL(38,10)
    facts[2]["fy"] = "FY24"
    path = tmp_path / "edgar/2026-12-20/20261220T090000Z-later"
    path.mkdir(parents=True)
    (path / f"companyfacts_CIK{APPLE}.json").write_text(json.dumps(document))
    key = "spark.sql.json.enablePartialResults"
    before = spark.conf.get(key) or "true"
    spark.conf.set(key, partial_results)
    try:
        rows = facts_of(bronze=edgar_rows(spark=spark, root=tmp_path)).collect()
    finally:
        spark.conf.set(key, before)

    # Every fact is kept, and only the values that did not parse are null.
    assert len(rows) == fixture_fact_count(cik=APPLE)
    by_accession_end = {
        (r.concept, r.accession_number, r.period_end, r.period_start): r for r in rows
    }

    def row_of(*, fact: dict[str, Any]) -> Row:
        start = date.fromisoformat(fact["start"]) if "start" in fact else None
        return by_accession_end[
            ("NetIncomeLoss", fact["accn"], date.fromisoformat(fact["end"]), start)
        ]

    assert row_of(fact=facts[0]).value is None
    assert row_of(fact=facts[1]).value is None
    assert row_of(fact=facts[2]).value == Decimal(facts[2]["val"])
    assert row_of(fact=facts[2]).fiscal_year is None
    assert row_of(fact=facts[3]).value == Decimal(facts[3]["val"])
    assert row_of(fact=facts[3]).fiscal_year == facts[3]["fy"]
    assert sum(r.value is None for r in rows) == 2


def test_instants_have_no_start(bronze_companyfacts: DataFrame) -> None:
    assets = facts_of(bronze=bronze_companyfacts).where(sf.col("concept") == "Assets")

    assert {(r.period_start, r.period_type) for r in assets.collect()} == {
        (None, "instant")
    }


def test_fact_key_hashes_the_identifying_parts(
    bronze_companyfacts: DataFrame,
) -> None:
    keys = {
        (r.concept, r.period_end, r.accession_number): r.fact_key
        for r in facts_of(bronze=bronze_companyfacts)
        .where(sf.col("entity_id") == APPLE)
        .collect()
    }

    duration = "|".join(
        [APPLE, "us-gaap", "NetIncomeLoss", "USD", "2023-10-01", "2024-09-28"]
        + ["0000320193-24-000123"]
    )
    instant = "|".join(
        [APPLE, "us-gaap", "Assets", "USD", "", "2024-09-28", "0000320193-24-000123"]
    )
    assert keys[("NetIncomeLoss", date(2024, 9, 28), "0000320193-24-000123")] == (
        hashlib.sha256(duration.encode()).hexdigest()
    )
    assert keys[("Assets", date(2024, 9, 28), "0000320193-24-000123")] == (
        hashlib.sha256(instant.encode()).hexdigest()
    )


def test_an_amendment_is_its_own_row_next_to_the_original(
    bronze_companyfacts: DataFrame,
) -> None:
    rows = (
        facts_of(bronze=bronze_companyfacts)
        .where(
            (sf.col("entity_id") == GOPRO)
            & (sf.col("concept") == "NetIncomeLoss")
            & (sf.col("period_start") == "2025-01-01")
            & (sf.col("period_end") == "2025-12-31")
            & sf.col("form_type").isin("10-K", "10-K/A")
        )
        .collect()
    )

    assert {(r.form_type, r.value) for r in rows} == {
        ("10-K", Decimal("-93487000")),
        ("10-K/A", Decimal("-92645000")),
    }


def test_insert_only_tables_keep_the_oldest_row_of_a_key(
    spark: SparkSession,
) -> None:
    rows = spark.createDataFrame(
        [
            (1, "k", "20261215T000000Z-2", "/new", "new"),
            (1, "k", "20261214T000000Z-1", "/old", "old"),
        ],
        "pipeline_version int, fact_key string, ingest_run_id string,"
        " source_file_path string, concept string",
    )

    assert [r.concept for r in FACTS.one_per_key(rows=rows).collect()] == ["old"]


def test_two_rows_of_a_key_in_one_file_always_keep_the_same_one(
    spark: SparkSession,
) -> None:
    """ADR 7: one fact reported twice in a filing with different values. Both
    rows have the same run and file, so only their data can decide."""
    values = [Decimal(v) for v in ("50", "30", "90", "10", "70")] + [None]
    rows = [(1, "k", "20261214T000000Z-1", "/f", v, "10-K") for v in values]
    schema = (
        "pipeline_version int, fact_key string, ingest_run_id string,"
        " source_file_path string, value decimal(38,10), form_type string"
    )

    kept = {
        FACTS.one_per_key(
            rows=spark.createDataFrame(rows[i:] + rows[:i], schema).repartition(4)
        )
        .collect()[0]
        .value
        for i in range(len(rows))
    }

    # The smallest value; a null value comes last.
    assert kept == {Decimal("10")}


def later_apple_file(*, spark: SparkSession, tmp_path: Path) -> DataFrame:
    """A later download of Apple's Company Facts: one new fact, and an existing
    fact whose value is different."""
    document = json.loads((FIXTURES / f"companyfacts_CIK{APPLE}.json").read_text())
    facts = document["facts"]["us-gaap"]["NetIncomeLoss"]["units"]["USD"]
    changed = next(
        f
        for f in facts
        if f["accn"] == "0000320193-24-000123"
        and f["end"] == "2024-09-28"
        and "start" in f
    )
    changed["val"] = 1
    facts.append({**changed, "accn": "0000320193-27-000001", "val": 2})
    path = tmp_path / "edgar/2026-12-20/20261220T090000Z-later"
    path.mkdir(parents=True)
    (path / f"companyfacts_CIK{APPLE}.json").write_text(json.dumps(document))
    raw = spark.read.format("binaryFile").load(str(path / "*.json"))
    return BronzeLoader.edgar_files(raw=raw)


def test_loader_inserts_new_facts_once_and_never_changes_one(
    spark: SparkSession, tmp_path: Path, bronze_companyfacts: DataFrame
) -> None:
    stream = SilverStream.COMPANYFACTS
    config = silver_config(
        spark=spark, tmp_path=tmp_path, stream=stream, bronze=bronze_companyfacts
    )
    loader = SilverLoader(spark=spark, config=config)
    total = fixture_fact_count()

    first = loader.load(stream=stream)
    second = loader.load(stream=stream)
    later_apple_file(spark=spark, tmp_path=tmp_path).write.mode("append").saveAsTable(
        config.bronze_table(stream=stream)
    )
    third = loader.load(stream=stream)

    assert first.inserted == {"facts": total}
    assert second.inserted == second.updated == {"facts": 0}
    assert third.inserted == {"facts": 1}
    assert third.updated == {"facts": 0}
    assert third.rows == {"facts": total + 1}
    values = {
        r.accession_number: r.value
        for r in spark.table(config.table(table=FACTS))
        .where(
            (sf.col("concept") == "NetIncomeLoss")
            & (sf.col("entity_id") == APPLE)
            & (sf.col("period_end") == "2024-09-28")
            & sf.col("period_start").isNotNull()
        )
        .collect()
    }
    # The first value of a key stands; the new filing is a new row.
    assert values["0000320193-24-000123"] == Decimal("93736000000")
    assert values["0000320193-27-000001"] == Decimal("2")
