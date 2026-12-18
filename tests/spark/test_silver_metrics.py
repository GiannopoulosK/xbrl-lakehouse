import hashlib
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from pyspark.sql import DataFrame, Row, SparkSession, functions as sf

from tests.spark.conftest import Landing, column_types, created_table, fsds_rows
from xbrl_lakehouse.common.schemas import (
    CanonicalMetric,
)
from xbrl_lakehouse.quality.rules import CANDIDATE_FACT_RULES
from xbrl_lakehouse.quality.tables import DQ_RESULTS
from xbrl_lakehouse.silver.metrics import MetricResolver, MetricsBuilder
from xbrl_lakehouse.silver.parsers import (
    FactsParser,
    FinancialStatementsParser,
    SubmissionsParser,
)
from xbrl_lakehouse.silver.schemas import (
    MetricMapping,
    MetricMappingRow,
    MetricResolution,
    MetricsConfig,
)
from xbrl_lakehouse.silver.tables import (
    FACTS,
    FACTS_QUARANTINE,
    FILINGS,
    METRIC_MAPPING,
    METRIC_VALUES,
)

APPLE = "0000320193"
EXXON = "0000034088"
WALMART = "0000104169"
HONEYWELL = "0000773840"
GOPRO = "0001500435"


SCHEMA = "metrics_fixtures"


@pytest.fixture(scope="module")
def fixture_tables(
    spark: SparkSession,
    landing: Landing,
    bronze_companyfacts: DataFrame,
    bronze_submissions: DataFrame,
) -> MetricsConfig:
    """silver.facts (from Company Facts and the data sets) and silver.filings
    from the fixtures, as tables: the resolution reads tables, and planning it
    over the parse would inline the parse many times over."""
    spark.sql(f"CREATE DATABASE IF NOT EXISTS {SCHEMA}")
    config = MetricsConfig(
        catalog="spark_catalog", silver_schema=SCHEMA, ops_schema=SCHEMA, run_id="r"
    )
    parsed = {
        FACTS: FactsParser.facts(
            bronze=bronze_companyfacts, pipeline_version=1
        ).unionByName(
            FinancialStatementsParser.facts(
                bronze=fsds_rows(spark=spark, root=landing.root), pipeline_version=1
            )
        ),
        FILINGS: SubmissionsParser.filings(
            bronze=bronze_submissions, pipeline_version=1
        ).withColumn("amends_accession", sf.lit(None).cast("string")),
    }
    for table, rows in parsed.items():
        name = config.table(table=table)
        spark.sql(f"DROP TABLE IF EXISTS {name}")
        table.create(spark=spark, full_name=name)
        rows.select(*spark.table(name).columns).write.mode("append").saveAsTable(name)
    return config


@pytest.fixture(scope="module")
def facts(spark: SparkSession, fixture_tables: MetricsConfig) -> DataFrame:
    return spark.table(fixture_tables.table(table=FACTS))


@pytest.fixture(scope="module")
def filings(spark: SparkSession, fixture_tables: MetricsConfig) -> DataFrame:
    return spark.table(fixture_tables.table(table=FILINGS))


@pytest.fixture(scope="module")
def mapping(spark: SparkSession) -> DataFrame:
    return MetricResolver.mapping_frame(spark=spark, mapping=MetricMapping.load())


@pytest.fixture(scope="module")
def resolution(
    facts: DataFrame, filings: DataFrame, mapping: DataFrame
) -> MetricResolution:
    return MetricResolver.resolve(
        facts=facts, filings=filings, mapping=mapping, mapping_version=1
    )


@pytest.fixture(scope="module")
def values(resolution: MetricResolution) -> list[Row]:
    return resolution.values.collect()


def value_of(
    *, rows: list[Row], entity: str, metric: str, end: str, accession: str
) -> Row:
    found = [
        r
        for r in rows
        if (r.entity_id, r.canonical_metric, r.period_end, r.accession_number)
        == (entity, metric, date.fromisoformat(end), accession)
    ]
    assert len(found) == 1, found
    return found[0]


def test_outputs_have_exactly_the_table_columns(
    spark: SparkSession, mapping: DataFrame, resolution: MetricResolution
) -> None:
    assert column_types(schema=mapping.schema) == column_types(
        schema=created_table(spark=spark, table=METRIC_MAPPING)
    )
    assert column_types(schema=resolution.values.schema) == column_types(
        schema=created_table(spark=spark, table=METRIC_VALUES)
    )
    assert column_types(schema=resolution.quarantine.schema) == column_types(
        schema=created_table(spark=spark, table=FACTS_QUARANTINE)
    )


def test_one_row_per_entity_metric_period_and_filing(values: list[Row]) -> None:
    keys = [r.metric_value_key for r in values]

    assert len(keys) == len(set(keys))


def test_exxon_revenue_is_its_sales_line_not_its_total(values: list[Row]) -> None:
    """From its FY2019 10-K on, Exxon's Revenues is "Total revenues and other
    income" (349,585M for 2024). From its FY2022 10-K the sales line is Revenues
    with a ProductOrService member, which its own mapping row names (ADR 12)."""
    sales = value_of(
        rows=values,
        entity=EXXON,
        metric="revenue",
        end="2024-12-31",
        accession="0000034088-25-000010",
    )

    assert sales.value == Decimal("339247000000")
    assert (sales.concept, sales.dimensions) == (
        "Revenues",
        "ProductOrService=SalesAndOtherOperatingRevenue",
    )
    assert sales.mapping_confidence == "low"
    assert sales.mapping_id.endswith(":" + sales.dimensions)


def test_the_value_key_hashes_entity_metric_period_and_filing(
    values: list[Row],
) -> None:
    accession = "0000320193-24-000123"
    revenue = value_of(
        rows=values,
        entity=APPLE,
        metric="revenue",
        end="2024-09-28",
        accession=accession,
    )
    assets = value_of(
        rows=values,
        entity=APPLE,
        metric="total_assets",
        end="2024-09-28",
        accession=accession,
    )

    # Gold keeps this key as history_key: changing how it is built changes
    # every history row's key.
    duration = f"{APPLE}|revenue|2023-10-01|2024-09-28|{accession}"
    instant = f"{APPLE}|total_assets||2024-09-28|{accession}"
    assert revenue.metric_value_key == hashlib.sha256(duration.encode()).hexdigest()
    assert assets.metric_value_key == hashlib.sha256(instant.encode()).hexdigest()


def test_values_of_an_annual_report(values: list[Row]) -> None:
    accession = "0000320193-24-000123"
    revenue = value_of(
        rows=values,
        entity=APPLE,
        metric="revenue",
        end="2024-09-28",
        accession=accession,
    )
    equity = value_of(
        rows=values,
        entity=APPLE,
        metric="total_equity",
        end="2024-09-28",
        accession=accession,
    )

    assert revenue.value == Decimal("391035000000")
    assert revenue.period_start == date(2023, 10, 1)
    assert revenue.concept == "RevenueFromContractWithCustomerExcludingAssessedTax"
    assert revenue.unit == "USD"
    assert revenue.null_reason is None
    # Apple reports no equity including non-controlling interests: priority 2.
    assert equity.value == Decimal("56950000000")
    assert equity.mapping_id == "total_equity:us-gaap:StockholdersEquity"
    assert equity.mapping_confidence == "medium"
    # The comparative year in the same filing is a row of its own.
    prior = value_of(
        rows=values,
        entity=APPLE,
        metric="revenue",
        end="2023-09-30",
        accession=accession,
    )
    assert prior.value == Decimal("383285000000")


def test_the_lowest_priority_present_wins(values: list[Row]) -> None:
    revenue = value_of(
        rows=values,
        entity=WALMART,
        metric="revenue",
        end="2026-01-31",
        accession="0000104169-26-000055",
    )

    assert revenue.mapping_id == "revenue:us-gaap:Revenues"
    assert revenue.value == Decimal("713163000000")


def test_only_fiscal_years_are_resolved(values: list[Row]) -> None:
    durations = [r for r in values if r.period_type == "duration" and r.period_start]

    assert durations
    assert all(
        335 <= (r.period_end - r.period_start).days + 1 <= 395 for r in durations
    )
    assert {r.form_type for r in values} <= {"10-K", "10-K/A"}


def test_total_liabilities_is_derived_when_not_reported(values: list[Row]) -> None:
    liabilities = value_of(
        rows=values,
        entity=HONEYWELL,
        metric="total_liabilities",
        end="2025-12-31",
        accession="0000773840-26-000013",
    )

    assert liabilities.is_derived
    assert liabilities.value == Decimal("73681000000") - Decimal("15030000000")
    assert liabilities.derived_from == (
        "liabilities_and_equity:us-gaap:LiabilitiesAndStockholdersEquity"
        " - total_equity:us-gaap:"
        "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"
    )
    assert liabilities.mapping_id is None
    assert liabilities.mapping_confidence == "medium"
    reported = value_of(
        rows=values,
        entity=APPLE,
        metric="total_liabilities",
        end="2024-09-28",
        accession="0000320193-24-000123",
    )
    assert not reported.is_derived


def test_a_metric_missing_from_an_annual_report_is_an_explicit_null(
    values: list[Row],
) -> None:
    operating = value_of(
        rows=values,
        entity=EXXON,
        metric="operating_income",
        end="2025-12-31",
        accession="0000034088-26-000045",
    )

    assert operating.value is None
    assert operating.null_reason == "not_reported"
    assert operating.form_type == "10-K"
    # Never derived, never zero; and nothing is expected of an amendment.
    gopro_amendment = [
        r for r in values if r.accession_number == "0001500435-26-000068"
    ]
    assert gopro_amendment
    assert all(r.null_reason is None for r in gopro_amendment)


def test_an_amendment_adds_its_own_row(values: list[Row]) -> None:
    original = value_of(
        rows=values,
        entity=GOPRO,
        metric="net_income",
        end="2025-12-31",
        accession="0001500435-26-000006",
    )
    amended = value_of(
        rows=values,
        entity=GOPRO,
        metric="net_income",
        end="2025-12-31",
        accession="0001500435-26-000068",
    )

    assert (original.value, amended.value) == (
        Decimal("-93487000"),
        Decimal("-92645000"),
    )
    assert amended.form_type == "10-K/A"


def fact_row(**overrides: Any) -> dict[str, Any]:
    row: dict[str, Any] = {
        "fact_key": "k",
        "entity_id": "0000000001",
        "taxonomy": "us-gaap",
        "concept": "Revenues",
        "unit": "USD",
        "dimensions": None,
        "period_start": date(2024, 1, 1),
        "period_end": date(2024, 12, 31),
        "accession_number": "0000000001-25-000001",
        "value": Decimal("100"),
        "period_type": "duration",
        "form_type": "10-K",
        "filed_date": date(2025, 2, 1),
        "fiscal_year": 2024,
        "fiscal_period": "FY",
        "frame": None,
        "concept_label": None,
        "source_file_path": "/f",
        "file_sha256": "h",
        "ingest_run_id": "r",
        "pipeline_version": 1,
        "updated_at": None,
    }
    row.update(overrides)
    return row


def synthetic(*rows: dict[str, Any], spark: SparkSession) -> DataFrame:
    schema = created_table(spark=spark, table=FACTS)
    return spark.createDataFrame(
        [tuple(r[f.name] for f in schema.fields) for r in rows], schema
    )


def no_filings(*, filings: DataFrame) -> DataFrame:
    return filings.limit(0)


def test_only_reports_with_facts_for_their_own_year_expect_every_metric(
    spark: SparkSession, filings: DataFrame, mapping: DataFrame
) -> None:
    """A short transition-period 10-KT has only prior-year comparatives, and a
    10-K whose report date is not its facts' period end has none at that date.
    Neither may get not_reported rows at a date that is not a year end."""
    complete, transition, off_date = "0000000001", "0000000002", "0000000003"
    reports = {
        # entity: (accession, form, report date)
        complete: ("0000000001-25-000001", "10-K", date(2024, 12, 31)),
        transition: ("0000000002-25-000001", "10-KT", date(2025, 3, 31)),
        off_date: ("0000000003-25-000001", "10-K", date(2024, 12, 30)),
    }
    facts = synthetic(
        *(
            fact_row(
                fact_key=entity,
                entity_id=entity,
                accession_number=accession,
                form_type=form,
                filed_date=date(2025, 5, 1),
            )
            for entity, (accession, form, _) in reports.items()
        ),
        spark=spark,
    )
    filing_rows = [
        {
            "entity_id": entity,
            "accession_number": accession,
            "form_type": form,
            "base_form": form,
            "is_amendment": False,
            "report_date": report_date,
            "filed_date": date(2025, 5, 1),
            "pipeline_version": 1,
        }
        for entity, (accession, form, report_date) in reports.items()
    ]
    report_filings = spark.createDataFrame(
        [tuple(r.get(f.name) for f in filings.schema.fields) for r in filing_rows],
        filings.schema,
    )

    result = MetricResolver.resolve(
        facts=facts, filings=report_filings, mapping=mapping, mapping_version=1
    )

    assert {r.entity_id: r.own_year for r in result.reports.collect()} == {
        complete: True,
        transition: False,
        off_date: False,
    }
    not_reported = result.values.where(sf.col("null_reason") == "not_reported")
    assert {r.entity_id for r in not_reported.collect()} == {complete}
    assert not_reported.count() == len(CanonicalMetric) - 1  # revenue is reported


def test_an_amendment_counts_when_the_original_report_has_no_facts(
    spark: SparkSession, filings: DataFrame, mapping: DataFrame
) -> None:
    """Capital One's FY2010 10-K has no XBRL; its 10-K/A six days later has. The
    10-K/A is then the year's report. Another company's amendment to a 10-K with
    facts adds nothing that is expected."""
    refiled, amended = "0000000001", "0000000002"
    filing_rows = [
        # entity, accession, form, amendment, filed, with facts
        (refiled, "0000000001-11-000001", "10-K", False, date(2011, 3, 1), False),
        (refiled, "0000000001-11-000002", "10-K/A", True, date(2011, 3, 7), True),
        (refiled, "0000000001-11-000003", "10-K/A", True, date(2011, 4, 1), True),
        (amended, "0000000002-11-000001", "10-K", False, date(2011, 3, 1), True),
        (amended, "0000000002-11-000002", "10-K/A", True, date(2011, 4, 1), True),
    ]
    facts = synthetic(
        *(
            fact_row(
                fact_key=accession,
                entity_id=entity,
                accession_number=accession,
                form_type=form,
                period_start=date(2010, 1, 1),
                period_end=date(2010, 12, 31),
                filed_date=filed,
            )
            for entity, accession, form, _, filed, has_facts in filing_rows
            if has_facts
        ),
        spark=spark,
    )
    report_filings = spark.createDataFrame(
        [
            tuple(
                {
                    "entity_id": entity,
                    "accession_number": accession,
                    "form_type": form,
                    "base_form": "10-K",
                    "is_amendment": amendment,
                    "report_date": date(2010, 12, 31),
                    "filed_date": filed,
                    "pipeline_version": 1,
                }.get(f.name)
                for f in filings.schema.fields
            )
            for entity, accession, form, amendment, filed, _ in filing_rows
        ],
        filings.schema,
    )

    result = MetricResolver.resolve(
        facts=facts, filings=report_filings, mapping=mapping, mapping_version=1
    )

    assert sorted(r.accession_number for r in result.reports.collect()) == [
        "0000000001-11-000002",
        "0000000002-11-000001",
    ]
    not_reported = result.values.where(sf.col("null_reason") == "not_reported")
    assert {r.accession_number for r in not_reported.collect()} == {
        "0000000001-11-000002",
        "0000000002-11-000001",
    }


def test_a_fact_with_dimensions_is_only_a_candidate_of_a_row_that_names_them(
    spark: SparkSession, filings: DataFrame, mapping: DataFrame
) -> None:
    """A segment of a mapped concept is not its total (ADR 12): the global
    Revenues row takes the total only."""
    facts = synthetic(
        fact_row(fact_key="total", value=Decimal("100")),
        fact_row(
            fact_key="segment",
            value=Decimal("60"),
            dimensions="ProductOrService=SalesAndOtherOperatingRevenue",
        ),
        spark=spark,
    )

    result = MetricResolver.resolve(
        facts=facts,
        filings=no_filings(filings=filings),
        mapping=mapping,
        mapping_version=1,
    )

    assert [r.fact_key for r in result.candidates.collect()] == ["total"]
    assert [r.value for r in result.values.collect()] == [Decimal("100")]


def test_different_values_at_one_priority_are_a_conflict(
    spark: SparkSession, filings: DataFrame, mapping: DataFrame
) -> None:
    facts = synthetic(
        fact_row(fact_key="a", unit="USD", value=Decimal("100")),
        fact_row(fact_key="b", unit="EUR", value=Decimal("90")),
        # Same value twice is not a conflict.
        fact_row(
            fact_key="c",
            concept="Assets",
            period_type="instant",
            period_start=None,
            unit="USD",
        ),
        spark=spark,
    )

    result = MetricResolver.resolve(
        facts=facts,
        filings=no_filings(filings=filings),
        mapping=mapping,
        mapping_version=1,
    )
    values = {r.canonical_metric: r for r in result.values.collect()}
    quarantine = result.quarantine.collect()

    assert values["revenue"].value is None
    assert values["revenue"].null_reason == "conflict"
    assert values["total_assets"].value == Decimal("100")
    assert {(r.fact_key, r.rule_id) for r in quarantine} == {
        ("a", "conflicting_values"),
        ("b", "conflicting_values"),
    }
    assert quarantine[0].reason == "2 different values at priority 1"


def test_hard_rules_quarantine_bad_candidates_before_resolution(
    spark: SparkSession, filings: DataFrame, mapping: DataFrame
) -> None:
    facts = synthetic(
        fact_row(fact_key="shares", unit="shares"),
        fact_row(
            fact_key="late",
            concept="NetIncomeLoss",
            period_end=date(2024, 12, 31),
            filed_date=date(2024, 6, 1),
        ),
        fact_row(fact_key="ok", concept="OperatingIncomeLoss"),
        # A value the parser could not read: null, so not resolved as revenue.
        fact_row(fact_key="blank", value=None),
        # Ends before it starts: quarantined, not dropped as "not annual".
        fact_row(
            fact_key="reversed",
            concept="OperatingIncomeLoss",
            period_start=date(2025, 1, 1),
            period_end=date(2024, 12, 31),
        ),
        spark=spark,
    )

    result = MetricResolver.resolve(
        facts=facts,
        filings=no_filings(filings=filings),
        mapping=mapping,
        mapping_version=1,
    )

    assert {(r.fact_key, r.rule_id) for r in result.quarantine.collect()} == {
        ("shares", "non_currency_unit"),
        ("late", "implausible_period"),
        ("blank", "unreadable_value"),
        ("reversed", "period_end_before_start"),
    }
    assert [r.canonical_metric for r in result.values.collect()] == ["operating_income"]


def test_a_mistagged_total_equity_falls_back_to_the_parents_equity(
    spark: SparkSession, filings: DataFrame, mapping: DataFrame
) -> None:
    """Nike's FY2016 10-K tags accumulated other comprehensive income as equity
    including non-controlling interests."""
    total = "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"

    def equity(*, entity: str, concept: str, value: str) -> dict[str, Any]:
        return fact_row(
            fact_key=f"{entity}-{concept}",
            entity_id=entity,
            concept=concept,
            value=Decimal(value),
            period_type="instant",
            period_start=None,
        )

    wrong, right = "0000000001", "0000000002"
    facts = synthetic(
        # A year of revenue, so that the balance sheet date is a year end.
        fact_row(fact_key="r1", entity_id=wrong),
        equity(entity=wrong, concept=total, value="318"),
        equity(entity=wrong, concept="StockholdersEquity", value="12258"),
        fact_row(fact_key="r2", entity_id=right),
        equity(entity=right, concept=total, value="12300"),
        equity(entity=right, concept="StockholdersEquity", value="12258"),
        spark=spark,
    )

    result = MetricResolver.resolve(
        facts=facts,
        filings=no_filings(filings=filings),
        mapping=mapping,
        mapping_version=1,
    )

    assert {
        (r.entity_id, r.value, r.concept)
        for r in result.values.where("canonical_metric = 'total_equity'").collect()
    } == {
        (wrong, Decimal("12258"), "StockholdersEquity"),
        (right, Decimal("12300"), total),
    }
    assert [(r.fact_key, r.rule_id) for r in result.quarantine.collect()] == [
        (f"{wrong}-{total}", "total_equity_below_parent")
    ]


def test_net_income_available_to_common_stands_in_only_when_checked(
    spark: SparkSession, filings: DataFrame, mapping: DataFrame
) -> None:
    """Without NetIncomeLoss, income available to common stockholders is net
    income where ProfitLoss less the non-controlling interests' share confirms it
    (Caterpillar), and not where preferred dividends come between (Broadcom)."""
    common = "NetIncomeLossAvailableToCommonStockholdersBasic"
    checked, preferred, reported = "0000000001", "0000000002", "0000000003"

    def income(*, entity: str, concept: str, value: str) -> dict[str, Any]:
        return fact_row(
            fact_key=f"{entity}-{concept}",
            entity_id=entity,
            concept=concept,
            value=Decimal(value),
        )

    facts = synthetic(
        income(entity=checked, concept=common, value="6093"),
        income(entity=checked, concept="ProfitLoss", value="6094"),
        income(
            entity=checked,
            concept="NetIncomeLossAttributableToNoncontrollingInterest",
            value="1",
        ),
        income(entity=preferred, concept=common, value="11223"),
        income(entity=preferred, concept="ProfitLoss", value="11495"),
        # NetIncomeLoss present: it wins, and the other is not checked.
        income(entity=reported, concept="NetIncomeLoss", value="700"),
        income(entity=reported, concept=common, value="650"),
        spark=spark,
    )

    result = MetricResolver.resolve(
        facts=facts,
        filings=no_filings(filings=filings),
        mapping=mapping,
        mapping_version=1,
    )

    assert {
        (r.entity_id, r.value, r.concept)
        for r in result.values.where("canonical_metric = 'net_income'").collect()
    } == {
        (checked, Decimal("6093"), common),
        (reported, Decimal("700"), "NetIncomeLoss"),
    }
    assert [(r.fact_key, r.rule_id) for r in result.quarantine.collect()] == [
        (f"{preferred}-{common}", "net_income_not_verified")
    ]


def test_sign_multiplier_and_entity_scope(
    spark: SparkSession, filings: DataFrame
) -> None:
    entity = "0000000001"
    row = MetricMappingRow(
        mapping_id=f"operating_income:ext:OperatingLossGain:{entity}",
        taxonomy="ext",
        concept="OperatingLossGain",
        canonical_metric="operating_income",
        entity_scope=entity,
        period_type="duration",
        unit_type="monetary",
        sign_multiplier=-1,
        priority=1,
        mapping_confidence="low",
        mapping_rationale="Test row with the opposite sign convention.",
        mapping_version=1,
    )
    mapping = MetricResolver.mapping_frame(
        spark=spark, mapping=MetricMapping(rows=(row,))
    )
    facts = synthetic(
        fact_row(fact_key="x", taxonomy="ext", concept="OperatingLossGain"),
        fact_row(
            fact_key="y",
            taxonomy="ext",
            concept="OperatingLossGain",
            entity_id="0000000002",
        ),
        spark=spark,
    )

    result = MetricResolver.resolve(
        facts=facts,
        filings=no_filings(filings=filings),
        mapping=mapping,
        mapping_version=1,
    )

    assert [(r.entity_id, r.value) for r in result.values.collect()] == [
        (entity, Decimal("-100"))
    ]


def test_a_company_specific_row_replaces_the_global_rows_of_its_metric(
    spark: SparkSession, filings: DataFrame
) -> None:
    """The planned Exxon fix: its Revenues is not revenue, so a company row maps
    another concept. Before, both rows applied at priority 1: a conflict."""
    exxon, other = "0000034088", "0000000002"
    common = {
        "taxonomy": "us-gaap",
        "canonical_metric": "revenue",
        "period_type": "duration",
        "unit_type": "monetary",
        "sign_multiplier": 1,
        "priority": 1,
        "mapping_rationale": "Test row for the company override.",
        "mapping_version": 1,
    }
    rows = (
        MetricMappingRow(
            mapping_id="revenue:us-gaap:Revenues",
            concept="Revenues",
            mapping_confidence="high",
            **common,
        ),
        MetricMappingRow(
            mapping_id=f"revenue:us-gaap:SalesRevenueNet:{exxon}",
            concept="SalesRevenueNet",
            entity_scope=exxon,
            valid_from_year=2020,
            mapping_confidence="medium",
            **common,
        ),
    )
    mapping = MetricResolver.mapping_frame(
        spark=spark, mapping=MetricMapping(rows=rows)
    )

    def year(*, entity: str, end: int, concept: str, value: str) -> dict[str, Any]:
        return fact_row(
            fact_key=f"{entity}-{end}-{concept}",
            entity_id=entity,
            concept=concept,
            value=Decimal(value),
            period_start=date(end, 1, 1),
            period_end=date(end, 12, 31),
            filed_date=date(end + 1, 2, 1),
            accession_number=f"{entity}-{end + 1 - 2000}-000001",
        )

    facts = synthetic(
        # From 2020 the company row applies: SalesRevenueNet, not Revenues.
        year(entity=exxon, end=2024, concept="Revenues", value="500"),
        year(entity=exxon, end=2024, concept="SalesRevenueNet", value="400"),
        # No SalesRevenueNet in 2023: no fallback to Revenues.
        year(entity=exxon, end=2023, concept="Revenues", value="450"),
        # Before 2020 the global row still applies.
        year(entity=exxon, end=2019, concept="Revenues", value="300"),
        # Other companies keep the global row.
        year(entity=other, end=2024, concept="Revenues", value="700"),
        year(entity=other, end=2024, concept="SalesRevenueNet", value="650"),
        spark=spark,
    )

    result = MetricResolver.resolve(
        facts=facts,
        filings=no_filings(filings=filings),
        mapping=mapping,
        mapping_version=1,
    )

    values = {
        (r.entity_id, r.period_end.year): (r.value, r.null_reason, r.mapping_id)
        for r in result.values.collect()
    }
    assert values == {
        (exxon, 2024): (Decimal("400"), None, rows[1].mapping_id),
        (exxon, 2019): (Decimal("300"), None, rows[0].mapping_id),
        (other, 2024): (Decimal("700"), None, rows[0].mapping_id),
    }
    assert result.quarantine.count() == 0


def test_builder_replaces_its_rows_and_records_quality_results(
    spark: SparkSession, tmp_path: Path, facts: DataFrame, filings: DataFrame
) -> None:
    name = tmp_path.name.replace("-", "_").lower()
    for schema in ("silver", "ops"):
        spark.sql(f"CREATE DATABASE IF NOT EXISTS {schema}_{name}")
    config = MetricsConfig(
        catalog="spark_catalog",
        silver_schema=f"silver_{name}",
        ops_schema=f"ops_{name}",
        run_id="run-1",
    )
    for table, rows in ((FACTS, facts), (FILINGS, filings)):
        rows.write.saveAsTable(config.table(table=table))

    shipped = len(MetricMapping.load().rows)
    first = MetricsBuilder(spark=spark, config=config).build()
    second = MetricsBuilder(
        spark=spark, config=config.model_copy(update={"run_id": "run-2"})
    ).build()

    assert first == second
    assert first.mapping_rows == shipped
    assert first.values > 0
    assert first.derived > 0
    assert first.nulls["not_reported"] > 0
    assert spark.table(config.table(table=METRIC_VALUES)).count() == (
        first.values + sum(first.nulls.values())
    )
    assert spark.table(config.table(table=METRIC_MAPPING)).count() == shipped
    results = spark.table(config.ops_table(table=DQ_RESULTS))
    # The candidate rules, conflicting_values, metric_not_reported and
    # report_without_own_year.
    assert results.where(sf.col("run_id") == "run-2").count() == (
        len(CANDIDATE_FACT_RULES) + 3
    )
    own_year = results.where(
        (sf.col("run_id") == "run-1") & (sf.col("rule_id") == "report_without_own_year")
    ).first()
    assert own_year is not None
    # Every 10-K of the five fixture companies covers its own year end.
    assert (own_year.failed_count, own_year.severity) == (0, "warning")
    assert own_year.checked_count > 0
    not_reported = results.where(
        (sf.col("run_id") == "run-1") & (sf.col("rule_id") == "metric_not_reported")
    ).first()
    assert not_reported is not None
    assert not_reported.failed_count == first.nulls["not_reported"]
    assert not_reported.severity == "warning"
