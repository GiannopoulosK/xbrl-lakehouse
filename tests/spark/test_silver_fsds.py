from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from pyspark.sql import DataFrame, SparkSession, functions as sf

from tests.spark.conftest import (
    Landing,
    column_types,
    created_table,
    fsds_rows,
    silver_config,
)
from xbrl_lakehouse.silver.parsers import FactsParser, FinancialStatementsParser
from xbrl_lakehouse.silver.schemas import SilverStream
from xbrl_lakehouse.silver.service import SilverLoader
from xbrl_lakehouse.silver.tables import FACTS

EXXON = "0000034088"
SALES = "ProductOrService=SalesAndOtherOperatingRevenue"


@pytest.fixture(scope="module")
def bronze_fsds(spark: SparkSession, landing: Landing) -> DataFrame:
    """Bronze rows for the landed data sets quarters."""
    return fsds_rows(spark=spark, root=landing.root).cache()


@pytest.fixture(scope="module")
def facts(bronze_fsds: DataFrame) -> DataFrame:
    return FinancialStatementsParser.facts(
        bronze=bronze_fsds, pipeline_version=1
    ).cache()


def test_transform_writes_exactly_the_table_columns(
    spark: SparkSession, facts: DataFrame
) -> None:
    schema = created_table(spark=spark, table=FACTS)

    assert column_types(schema=facts.schema) == column_types(schema=schema)


def test_every_fact_has_a_unique_key(facts: DataFrame) -> None:
    assert facts.count() > 0
    assert facts.select("fact_key").distinct().count() == facts.count()


def test_exxon_sales_line_is_a_dimensional_revenues_fact(facts: DataFrame) -> None:
    """From its FY2022 10-K on, Exxon reports Sales and other operating revenue
    only as Revenues with a ProductOrService member (ADR 8, ADR 12)."""
    rows = facts.where(
        (sf.col("entity_id") == EXXON)
        & (sf.col("concept") == "Revenues")
        & (sf.col("dimensions") == SALES)
        & (sf.col("period_end") == "2024-12-31")
        & (sf.col("accession_number") == "0000034088-25-000010")
    ).collect()

    assert len(rows) == 1
    fact = rows[0]
    assert fact.value == Decimal("339247000000")
    assert (fact.period_start, fact.period_type) == (date(2024, 1, 1), "duration")
    assert (fact.taxonomy, fact.unit) == ("us-gaap", "USD")
    assert (fact.form_type, fact.filed_date) == ("10-K", date(2025, 2, 19))
    assert (fact.fiscal_year, fact.fiscal_period) == (2024, "FY")
    assert fact.frame is None
    assert fact.source_file_path.endswith("fsds_2025q1.zip")


def test_only_what_company_facts_leaves_out(facts: DataFrame) -> None:
    """Standard facts without dimensions come from Company Facts already."""
    standard = facts.where(
        (sf.col("taxonomy") != FinancialStatementsParser.CUSTOM_TAXONOMY)
        & sf.col("dimensions").isNull()
    )

    assert standard.count() == 0
    assert facts.where(sf.col("taxonomy") == "ext").count() > 0
    assert facts.where(sf.col("dimensions").isNotNull()).count() > 0


def test_custom_concepts_have_their_label(facts: DataFrame) -> None:
    rows = facts.where(
        (sf.col("taxonomy") == FinancialStatementsParser.CUSTOM_TAXONOMY)
        & (sf.col("concept") == "CrudeOilAndProductPurchases")
    ).collect()

    assert rows
    assert {r.concept_label for r in rows} == {"Crude oil and product purchases"}


def test_instants_have_no_start(facts: DataFrame) -> None:
    instants = facts.where(sf.col("period_type") == "instant")

    assert instants.count() > 0
    assert instants.where(sf.col("period_start").isNotNull()).count() == 0


def test_a_fact_without_dimensions_hashes_as_company_facts_does(
    facts: DataFrame,
) -> None:
    """ADR 7's key for a fact without dimensions; the dimensions join the key
    only where there are some."""
    parts = {
        "entity_id": sf.col("entity_id"),
        "taxonomy": sf.col("taxonomy"),
        "concept": sf.col("concept"),
        "unit": sf.col("unit"),
        "period_start": sf.col("period_start"),
        "period_end": sf.col("period_end"),
        "accession_number": sf.col("accession_number"),
    }
    rows = facts.select(
        sf.col("dimensions").isNull().alias("plain"),
        (sf.col("fact_key") == FactsParser.fact_key(**parts)).alias("same"),
    ).distinct()

    assert {(r.plain, r.same) for r in rows.collect()} == {
        (True, True),
        (False, False),
    }


def test_a_line_with_the_wrong_number_of_fields_is_skipped(
    spark: SparkSession, bronze_fsds: DataFrame
) -> None:
    """A num.txt line with fewer fields than its header is not read."""
    sales = bronze_fsds.where(
        (sf.col("member") == "num.txt")
        & sf.col("line").contains("SalesAndOtherOperatingRevenue;")
    )
    short = sales.withColumn("line", sf.substring_index(sf.col("line"), "\t", 3))
    others = bronze_fsds.join(
        sales, ["file_path", "member", "line_number"], "left_anti"
    )

    facts = FinancialStatementsParser.facts(
        bronze=others.unionByName(short), pipeline_version=1
    )

    assert sales.count() > 0
    assert facts.where(sf.col("dimensions") == SALES).count() == 0


def test_loader_reads_whole_quarters_and_inserts_each_fact_once(
    spark: SparkSession, tmp_path: Path, bronze_fsds: DataFrame, facts: DataFrame
) -> None:
    stream = SilverStream.FSDS
    config = silver_config(
        spark=spark, tmp_path=tmp_path, stream=stream, bronze=bronze_fsds
    )
    loader = SilverLoader(spark=spark, config=config)
    total = facts.count()

    first = loader.load(stream=stream)
    second = loader.load(stream=stream)

    assert first.inserted == {"facts": total}
    assert second.inserted == second.updated == {"facts": 0}
    assert first.rows == {"facts": total}


def test_a_batch_with_part_of_a_quarter_merges_the_whole_quarter(
    spark: SparkSession, tmp_path: Path, bronze_fsds: DataFrame, facts: DataFrame
) -> None:
    """The stream may split a quarter file's lines across batches. Each batch
    reads its files' lines again from Bronze, so num.txt meets sub.txt."""
    stream = SilverStream.FSDS
    config = silver_config(
        spark=spark, tmp_path=tmp_path, stream=stream, bronze=bronze_fsds
    )
    target = config.table(table=FACTS)
    FACTS.create(spark=spark, full_name=target)
    quarter = bronze_fsds.where(sf.col("file_path").endswith("fsds_2025q1.zip"))

    # As foreachBatch calls it: the batch and its ID by position.
    SilverLoader.merge_batch(
        quarter.where(sf.col("member") == "num.txt"), 0, config=config, stream=stream
    )

    expected = facts.where(sf.col("source_file_path").endswith("fsds_2025q1.zip"))
    assert expected.count() > 0
    assert spark.table(target).count() == expected.count()
