import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from pyspark.sql import DataFrame, SparkSession, functions as sf

from tests.spark.conftest import (
    ESEF_FIXTURES,
    Landing,
    column_types,
    created_table,
    esef_rows,
    silver_config,
)
from xbrl_lakehouse.silver.parsers import EsefParser, FactsParser
from xbrl_lakehouse.silver.schemas import SilverStream
from xbrl_lakehouse.silver.service import SilverLoader
from xbrl_lakehouse.silver.tables import ENTITIES, FACTS, FILINGS

KONE = "2138001CNF45JP5XZK38"
KONE_2025 = f"{KONE}-2025-12-31-ESEF-FI-0"
TOTAL = "529900S21EQ1BO4ESM68"
TOTAL_2025 = f"{TOTAL}-2025-12-31-ESEF-GB-0"
REPORTS = sorted(ESEF_FIXTURES.glob("xbrl_json_*.json"))


@pytest.fixture(scope="module")
def bronze_index(spark: SparkSession, esef_landing: Landing) -> DataFrame:
    return esef_rows(
        spark=spark, root=esef_landing.root, glob="esef/*/*/index_*.json"
    ).cache()


@pytest.fixture(scope="module")
def bronze_reports(spark: SparkSession, esef_landing: Landing) -> DataFrame:
    return esef_rows(
        spark=spark, root=esef_landing.root, glob="esef/*/*/xbrl_json_*.json"
    ).cache()


@pytest.fixture(scope="module")
def reports(bronze_reports: DataFrame, bronze_index: DataFrame) -> DataFrame:
    """Report rows widened with their index entries, as merge_batch does."""
    return EsefParser.with_index(reports=bronze_reports, index=bronze_index).cache()


@pytest.fixture(scope="module")
def facts(reports: DataFrame) -> DataFrame:
    return EsefParser.facts(bronze=reports, pipeline_version=1).cache()


def fixture_facts(*, filing_id: str) -> list[dict[str, Any]]:
    path = ESEF_FIXTURES / f"xbrl_json_{filing_id}.json"
    return list(json.loads(path.read_bytes())["facts"].values())


def test_transforms_write_exactly_the_table_columns(
    spark: SparkSession, reports: DataFrame
) -> None:
    """Every column the merge writes; amends_accession is derived later."""
    for table, parser in SilverLoader.PARSERS[SilverStream.ESEF].items():
        rows = parser(bronze=reports, pipeline_version=1)
        schema = created_table(spark=spark, table=table)
        written = table.written_columns(columns=schema.fieldNames())

        expected = [(n, t) for n, t in column_types(schema=schema) if n in written]
        assert column_types(schema=rows.schema) == expected, table.name


def test_every_numeric_fact_becomes_a_row(facts: DataFrame) -> None:
    """Text facts (no unit) are left out. A report states some facts twice,
    as in a statement and a note; they share a key, and the merge keeps one."""
    kone = facts.where(sf.col("accession_number") == KONE_2025)
    numeric = [
        f for f in fixture_facts(filing_id=KONE_2025) if "unit" in f["dimensions"]
    ]

    assert kone.count() == len(numeric)
    assert facts.count() == sum(
        1
        for path in REPORTS
        for f in json.loads(path.read_bytes())["facts"].values()
        if "unit" in f["dimensions"]
    )


def test_a_duration_ends_the_day_before_its_exclusive_end(facts: DataFrame) -> None:
    [row] = facts.where(
        (sf.col("accession_number") == KONE_2025)
        & (sf.col("concept") == "Revenue")
        & (sf.col("period_end") == date(2025, 12, 31))
        & sf.col("dimensions").isNull()
    ).collect()

    assert (row.taxonomy, row.unit, row.period_type) == ("ifrs-full", "EUR", "duration")
    assert row.period_start == date(2025, 1, 1)
    assert row.value == Decimal("11245200000")
    assert row.entity_id == KONE
    assert row.form_type == EsefParser.FORM_TYPE
    # KONE's report has a publication date in the index.
    assert row.filed_date == date(2026, 2, 6)


def test_an_instant_at_midnight_is_the_day_before(facts: DataFrame) -> None:
    """2025-01-01T00:00:00 is the opening balance: the end of 2024-12-31."""
    rows = facts.where(
        (sf.col("accession_number") == KONE_2025)
        & (sf.col("concept") == "Equity")
        & (sf.col("dimensions") == "ComponentsOfEquityAxis=IssuedCapitalMember")
        & (sf.col("period_end") == date(2024, 12, 31))
    ).collect()

    assert {(r.period_start, r.period_type, r.value) for r in rows} == {
        (None, "instant", Decimal("66200000"))
    }


def test_a_filer_defined_concept_is_ext_without_its_prefix(facts: DataFrame) -> None:
    [row] = facts.where(
        (sf.col("accession_number") == TOTAL_2025)
        & (sf.col("concept") == "RevenueFromContractsWithCustomersExcludingExciseTax")
        & (sf.col("period_end") == date(2025, 12, 31))
        & sf.col("dimensions").isNull()
    ).collect()

    assert (row.taxonomy, row.unit) == ("ext", "USD")
    assert row.value == Decimal("182344000000")
    # TotalEnergies' report has no publication date: the date the site added it.
    assert row.filed_date == date(2026, 4, 7)


def test_compound_units_lose_every_prefix(facts: DataFrame) -> None:
    units = {r.unit for r in facts.select("unit").distinct().collect()}

    assert {"EUR", "EUR/shares", "DKK", "USD", "shares"} <= units
    assert not any(":" in unit for unit in units)


def test_a_fact_without_dimensions_hashes_as_company_facts_does(
    facts: DataFrame,
) -> None:
    rows = facts.where(sf.col("dimensions").isNull()).limit(5)
    expected = FactsParser.fact_key(
        entity_id=sf.col("entity_id"),
        taxonomy=sf.col("taxonomy"),
        concept=sf.col("concept"),
        unit=sf.col("unit"),
        period_start=sf.col("period_start"),
        period_end=sf.col("period_end"),
        accession_number=sf.col("accession_number"),
    )

    assert rows.where(sf.col("fact_key") != expected).count() == 0


def test_each_report_is_a_filing(reports: DataFrame) -> None:
    filings = {
        r.accession_number: r
        for r in EsefParser.filings(bronze=reports, pipeline_version=1).collect()
    }

    assert sorted(filings) == sorted(p.name[10:-5] for p in REPORTS)
    kone = filings[KONE_2025]
    assert (kone.entity_id, kone.form_type, kone.is_amendment) == (
        KONE,
        EsefParser.FORM_TYPE,
        False,
    )
    assert kone.report_date == date(2025, 12, 31)
    assert (kone.filing_date, kone.filing_date_source) == (
        date(2026, 2, 6),
        "xbrl_filings_published",
    )
    assert kone.filing_url.startswith(f"https://filings.xbrl.org/{KONE}/2025-12-31/")
    total = filings[TOTAL_2025]
    assert (total.filing_date, total.filing_date_source) == (
        date(2026, 4, 7),
        "xbrl_filings_date_added",
    )


def test_entities_take_their_name_from_the_index(reports: DataFrame) -> None:
    rows = EsefParser.entities(bronze=reports, pipeline_version=1).collect()

    names = {r.entity_id: r.name for r in rows}
    assert names[KONE] == "KONE OYJ"
    assert names[TOTAL] == "TotalEnergies SE"
    assert {(r.lei == r.entity_id, r.fiscal_year_end) for r in rows} == {(True, "1231")}


def test_a_report_missing_from_the_index_still_loads(
    bronze_reports: DataFrame, bronze_index: DataFrame
) -> None:
    """Its facts load; its filing has no date, and its period end comes from the
    filing ID."""
    reports = EsefParser.with_index(
        reports=bronze_reports.where(sf.col("file_path").contains(KONE_2025)),
        index=bronze_index.limit(0),
    )

    [filing] = EsefParser.filings(bronze=reports, pipeline_version=1).collect()
    facts = EsefParser.facts(bronze=reports, pipeline_version=1)

    assert (filing.report_date, filing.filing_date) == (date(2025, 12, 31), None)
    assert facts.count() > 0
    assert facts.where(sf.col("filed_date").isNotNull()).count() == 0


def test_loader_merges_reports_once(
    spark: SparkSession,
    tmp_path: Path,
    bronze_reports: DataFrame,
    bronze_index: DataFrame,
) -> None:
    config = silver_config(
        spark=spark, tmp_path=tmp_path, stream=SilverStream.ESEF, bronze=bronze_reports
    )
    bronze_index.write.saveAsTable(config.esef_index_table)
    loader = SilverLoader(spark=spark, config=config)

    # Facts stated twice in a report have one key.
    keys = (
        EsefParser.facts(
            bronze=EsefParser.with_index(reports=bronze_reports, index=bronze_index),
            pipeline_version=1,
        )
        .select("fact_key")
        .distinct()
        .count()
    )

    first = loader.load(stream=SilverStream.ESEF)
    second = loader.load(stream=SilverStream.ESEF)

    assert first.inserted["filings"] == len(REPORTS)
    assert first.inserted["entities"] == 5
    assert first.inserted["facts"] == keys
    assert second.inserted == dict.fromkeys(second.inserted, 0)
    assert second.updated == dict.fromkeys(second.updated, 0)
    assert first.rows[FACTS.name] == keys
    assert first.rows[FILINGS.name] == len(REPORTS)
    assert first.rows[ENTITIES.name] == 5
