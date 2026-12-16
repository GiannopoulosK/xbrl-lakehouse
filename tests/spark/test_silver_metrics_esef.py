from datetime import date
from decimal import Decimal

import pytest
from pyspark.sql import DataFrame, SparkSession, functions as sf

from tests.spark.conftest import Landing, esef_rows
from xbrl_lakehouse.silver.metrics import MetricResolver
from xbrl_lakehouse.silver.parsers import EsefParser
from xbrl_lakehouse.silver.schemas import MetricMapping, MetricResolution, MetricsConfig
from xbrl_lakehouse.silver.tables import FACTS, FILINGS

SCHEMA = "metrics_esef"
KONE = "2138001CNF45JP5XZK38"
CARLSBERG = "5299001O0WJQYB5GYZ19"
TOTAL = "529900S21EQ1BO4ESM68"
NOVO = "549300DAQ1CVT6CXN342"
HEINEKEN = "724500K5PTPSST86UQ23"
METRICS = (
    "revenue",
    "operating_income",
    "net_income",
    "total_assets",
    "total_liabilities",
    "cash",
    "total_equity",
    "liabilities_and_equity",
)
# Each report's own fiscal year, in millions of its reporting currency, read off
# the fixtures, in METRICS order. None is not_reported. Liabilities of KONE,
# TotalEnergies and Heineken are derived: they present no total.
EXPECTED: dict[tuple[str, int], tuple[str | None, ...]] = {
    (KONE, 2024): (
        "11098.4",
        "1249",
        "951.3",
        "9284.3",
        "6391.2",
        "576",
        "2893.1",
        "9284.3",
    ),
    (KONE, 2025): (
        "11245.2",
        "1336.2",
        "980.1",
        "9052",
        "6225.2",
        "440.5",
        "2826.8",
        "9052",
    ),
    # Carlsberg presents only operating profit before special items: not mapped.
    (CARLSBERG, 2024): (
        "75011",
        None,
        "9116",
        "113328",
        "82716",
        "11542",
        "30612",
        "113328",
    ),
    (CARLSBERG, 2025): (
        "89095",
        None,
        "5955",
        "153955",
        "123279",
        "9585",
        "30676",
        "153955",
    ),
    # TotalEnergies: revenue after excise taxes; no operating profit line.
    (TOTAL, 2024): (
        "195610",
        None,
        "15758",
        "285487",
        "165232",
        "25844",
        "120255",
        "285487",
    ),
    (TOTAL, 2025): (
        "182344",
        None,
        "13127",
        "291055",
        "173532",
        "26202",
        "117523",
        "291055",
    ),
    # Novo Nordisk: net income is ProfitLoss (no non-controlling interests).
    (NOVO, 2024): (
        "290403",
        "128339",
        "100988",
        "465795",
        "322309",
        "15655",
        "143486",
        "465795",
    ),
    (NOVO, 2025): (
        "309064",
        "127658",
        "102434",
        "542902",
        "348855",
        "26464",
        "194047",
        "542902",
    ),
    # Heineken: revenue less excise tax expense.
    (HEINEKEN, 2024): (
        "29821",
        "3517",
        "978",
        "53773",
        "31371",
        "2350",
        "22402",
        "53773",
    ),
    (HEINEKEN, 2025): (
        "28753",
        "3406",
        "1885",
        "53753",
        "33139",
        "4773",
        "20614",
        "53753",
    ),
}


@pytest.fixture(scope="module")
def resolution(spark: SparkSession, esef_landing: Landing) -> MetricResolution:
    """silver.facts and silver.filings from the ESEF fixtures, as tables, and
    the metrics resolved over them with the shipped mapping."""
    spark.sql(f"CREATE DATABASE IF NOT EXISTS {SCHEMA}")
    config = MetricsConfig(
        catalog="spark_catalog", silver_schema=SCHEMA, ops_schema=SCHEMA, run_id="r"
    )
    reports = EsefParser.with_index(
        reports=esef_rows(
            spark=spark, root=esef_landing.root, glob="esef/*/*/xbrl_json_*.json"
        ),
        index=esef_rows(
            spark=spark, root=esef_landing.root, glob="esef/*/*/index_*.json"
        ),
    )
    parsed = {
        FACTS: FACTS.one_per_key(
            rows=EsefParser.facts(bronze=reports, pipeline_version=1)
        ),
        FILINGS: EsefParser.filings(bronze=reports, pipeline_version=1).withColumn(
            "amends_accession", sf.lit(None).cast("string")
        ),
    }
    for table, rows in parsed.items():
        name = config.table(table=table)
        spark.sql(f"DROP TABLE IF EXISTS {name}")
        table.create(spark=spark, full_name=name)
        rows.select(*spark.table(name).columns).write.mode("append").saveAsTable(name)
    return MetricResolver.resolve(
        facts=spark.table(config.table(table=FACTS)),
        filings=spark.table(config.table(table=FILINGS)),
        mapping=MetricResolver.mapping_frame(spark=spark, mapping=MetricMapping.load()),
        mapping_version=1,
    )


@pytest.fixture(scope="module")
def own_years(resolution: MetricResolution) -> DataFrame:
    """Each report's values for its own fiscal year end."""
    return resolution.values.where(
        sf.col("period_end")
        == sf.to_date(sf.substring(sf.col("accession_number"), 22, 10))
    ).cache()


def test_every_report_has_its_eight_metrics(own_years: DataFrame) -> None:
    found: dict[tuple[str, int], dict[str, Decimal | None]] = {}
    for row in own_years.collect():
        key = (row.entity_id, row.period_end.year)
        found.setdefault(key, {})[row.canonical_metric] = row.value

    expected = {
        key: {
            metric: None if value is None else Decimal(value) * 1_000_000
            for metric, value in zip(METRICS, values, strict=True)
        }
        for key, values in EXPECTED.items()
    }
    assert found == expected


def test_values_carry_the_reporting_currency(own_years: DataFrame) -> None:
    currencies = {
        (r.entity_id, r.unit)
        for r in own_years.where(sf.col("value").isNotNull()).collect()
    }

    assert currencies == {
        (KONE, "EUR"),
        (CARLSBERG, "DKK"),
        (TOTAL, "USD"),
        (NOVO, "DKK"),
        (HEINEKEN, "EUR"),
    }


def test_company_rows_replace_the_global_ones(own_years: DataFrame) -> None:
    used = {
        (r.entity_id, r.canonical_metric): (r.taxonomy, r.concept)
        for r in own_years.where(sf.col("period_end") == date(2025, 12, 31)).collect()
        if r.concept is not None
    }

    assert used[(TOTAL, "revenue")] == (
        "ext",
        "RevenueFromContractsWithCustomersExcludingExciseTax",
    )
    assert used[(HEINEKEN, "revenue")] == ("ext", "RevenueLessExciseTaxExpense")
    assert used[(NOVO, "net_income")] == ("ifrs-full", "ProfitLoss")
    assert used[(KONE, "net_income")] == (
        "ifrs-full",
        "ProfitLossAttributableToOwnersOfParent",
    )
    assert used[(KONE, "revenue")] == ("ifrs-full", "Revenue")


def test_no_esef_fact_is_quarantined(resolution: MetricResolution) -> None:
    assert resolution.quarantine.count() == 0


def test_a_report_restating_last_year_is_a_second_version(
    resolution: MetricResolution,
) -> None:
    """The FY2025 report states FY2024 again: a second value for FY2024, from
    another filing, as for EDGAR (ADR 10)."""
    rows = resolution.values.where(
        (sf.col("entity_id") == KONE)
        & (sf.col("canonical_metric") == "revenue")
        & (sf.col("period_end") == date(2024, 12, 31))
    ).collect()

    assert {r.accession_number for r in rows} == {
        f"{KONE}-2024-12-31-ESEF-FI-1",
        f"{KONE}-2025-12-31-ESEF-FI-0",
    }
