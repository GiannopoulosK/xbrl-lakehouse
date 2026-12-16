from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from pyspark.sql import DataFrame, SparkSession, functions as sf

from tests.spark.conftest import (
    ECB_FIXTURES,
    Landing,
    column_types,
    created_table,
    ecb_rows,
    silver_config,
)
from xbrl_lakehouse.silver.parsers import ExchangeRatesParser
from xbrl_lakehouse.silver.schemas import SilverStream
from xbrl_lakehouse.silver.service import SilverLoader
from xbrl_lakehouse.silver.tables import EXCHANGE_RATES

HEADER = "KEY,FREQ,CURRENCY,CURRENCY_DENOM,EXR_TYPE,EXR_SUFFIX,TIME_PERIOD,OBS_VALUE"


@pytest.fixture(scope="module")
def bronze_rates(spark: SparkSession, ecb_landing: Landing) -> DataFrame:
    return ecb_rows(spark=spark, root=ecb_landing.root).cache()


@pytest.fixture(scope="module")
def rates(bronze_rates: DataFrame) -> DataFrame:
    return ExchangeRatesParser.rates(bronze=bronze_rates, pipeline_version=1).cache()


def fixture_lines() -> list[list[str]]:
    return [
        line.split(",")
        for path in sorted(ECB_FIXTURES.glob("exr_*.csv"))
        for line in path.read_text().splitlines()[1:]
    ]


def test_transform_writes_exactly_the_table_columns(
    spark: SparkSession, rates: DataFrame
) -> None:
    schema = created_table(spark=spark, table=EXCHANGE_RATES)

    assert column_types(schema=rates.schema) == column_types(schema=schema)


def test_every_line_becomes_a_rate(rates: DataFrame) -> None:
    lines = fixture_lines()

    assert rates.count() == len(lines)
    assert {r.currency for r in rates.select("currency").distinct().collect()} == {
        "DKK",
        "GBP",
        "USD",
    }
    usd = rates.where(
        (sf.col("currency") == "USD") & (sf.col("rate_date") == date(2025, 12, 31))
    ).collect()
    assert [r.rate for r in usd] == [Decimal("1.17500000")]
    dkk = rates.where(
        (sf.col("currency") == "DKK") & (sf.col("rate_date") == date(2024, 12, 31))
    ).collect()
    assert [r.rate for r in dkk] == [Decimal("7.45780000")]
    assert {r.pipeline_version for r in rates.collect()} == {1}


def test_lines_that_state_no_euro_reference_rate_are_dropped(
    spark: SparkSession,
) -> None:
    content = "\r\n".join(
        [
            HEADER,
            "EXR.D.USD.EUR.SP00.A,D,USD,EUR,SP00,A,2025-01-02,1.0321",
            # No rate that day.
            "EXR.D.USD.EUR.SP00.A,D,USD,EUR,SP00,A,2025-01-03,NaN",
            # A monthly average, and a rate against another currency.
            "EXR.M.USD.EUR.SP00.A,M,USD,EUR,SP00,A,2025-01,1.0354",
            "EXR.D.EUR.USD.SP00.A,D,EUR,USD,SP00,A,2025-01-02,0.97",
            # Too few fields, and a date that does not parse.
            "EXR.D.USD.EUR.SP00.A,D,USD",
            "EXR.D.USD.EUR.SP00.A,D,USD,EUR,SP00,A,someday,1.03",
            "",
        ]
    )
    bronze = spark.createDataFrame(
        [("/ecb/2026-12-16/r/exr_2025.csv", "0" * 64, "r", content)],
        "file_path string, sha256 string, ingest_run_id string, content string",
    )

    rows = ExchangeRatesParser.rates(bronze=bronze, pipeline_version=1).collect()

    assert [(r.currency, r.rate_date, r.rate) for r in rows] == [
        ("USD", date(2025, 1, 2), Decimal("1.03210000"))
    ]
    assert rows[0].source_file_path == "/ecb/2026-12-16/r/exr_2025.csv"


def test_loading_twice_changes_nothing(
    spark: SparkSession, tmp_path: Path, bronze_rates: DataFrame
) -> None:
    config = silver_config(
        spark=spark, tmp_path=tmp_path, stream=SilverStream.ECB, bronze=bronze_rates
    )
    loader = SilverLoader(spark=spark, config=config)

    first = loader.load(stream=SilverStream.ECB)
    second = loader.load(stream=SilverStream.ECB)

    lines = len(fixture_lines())
    assert first.inserted == {"exchange_rates": lines}
    assert second.inserted == {"exchange_rates": 0}
    assert second.updated == {"exchange_rates": 0}
    assert second.rows == {"exchange_rates": lines}
