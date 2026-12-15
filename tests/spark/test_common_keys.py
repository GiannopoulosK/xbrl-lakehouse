import hashlib
from datetime import date

from pyspark.sql import SparkSession, functions as sf

from xbrl_lakehouse.common.keys import KeyHash


def sha256(*, text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def test_the_key_is_the_sha256_of_the_parts_joined_with_bars(
    spark: SparkSession,
) -> None:
    row = spark.createDataFrame(
        [("0000320193", date(2024, 9, 28), 7)], "entity string, end date, n int"
    )

    key = row.select(
        KeyHash.sha256(sf.col("entity"), sf.col("end"), sf.col("n")).alias("key")
    ).take(1)[0]["key"]

    assert key == sha256(text="0000320193|2024-09-28|7")


def test_a_null_part_hashes_as_empty_and_keeps_its_place(
    spark: SparkSession,
) -> None:
    rows = spark.createDataFrame(
        [("a", None, "b"), ("a", "b", None)], "x string, y string, z string"
    )

    keys = [
        r["key"]
        for r in rows.select(
            KeyHash.sha256(sf.col("x"), sf.col("y"), sf.col("z")).alias("key")
        ).collect()
    ]

    assert keys == [sha256(text="a||b"), sha256(text="a|b|")]
