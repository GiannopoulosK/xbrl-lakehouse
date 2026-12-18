import os
import re
from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
import yaml
from pyspark.sql import SparkSession

from xbrl_lakehouse.api.errors import UnknownFactError
from xbrl_lakehouse.api.repository import GoldRepository
from xbrl_lakehouse.api.schemas import CurrencyChoice, FinancialValue
from xbrl_lakehouse.common.schemas import CanonicalMetric
from xbrl_lakehouse.integrations.postgres.client import PostgresClient
from xbrl_lakehouse.integrations.postgres.errors import PostgresError
from xbrl_lakehouse.integrations.postgres.schemas import TableLoad
from xbrl_lakehouse.serving.service import GoldSync

DBT = Path(__file__).resolve().parents[2] / "dbt"
US = "0000000001"
D100, D110 = Decimal(100), Decimal(110)
DK = "549300AAAAAAAAAAAA01"
# make test-postgres and CI set it. The tests use a schema of their own.
POSTGRES_URL = os.environ.get("XBRL_TEST_DATABASE_URL")
needs_postgres = pytest.mark.skipif(
    POSTGRES_URL is None, reason="XBRL_TEST_DATABASE_URL is not set"
)
SPARK_GOLD = "`spark_catalog`.`api_gold`"
ORIGINAL, AMENDED, ASSETS, MISSING, EQUITY, DANISH = (c * 64 for c in "abcdef")


class SparkReader:
    """Runs the API's queries on local Spark. The Delta extension's parser loses
    bound parameters, so they are written into the statement as literals here; the
    warehouse binds them."""

    def __init__(self, *, spark: SparkSession) -> None:
        self._spark = spark

    def query(
        self, *, statement: str, parameters: Mapping[str, str | int | date]
    ) -> list[dict[str, object]]:
        assert set(re.findall(r":([a-z_]\w*)", statement)) == set(parameters)
        bound = re.sub(
            r":([a-z_]\w*)",
            lambda m: self._literal(value=parameters[m[1]]),
            statement,
        )
        return [row.asDict() for row in self._spark.sql(bound).collect()]

    @staticmethod
    def _literal(*, value: str | int | date) -> str:
        if isinstance(value, int):
            return str(value)
        return f"DATE'{value}'" if isinstance(value, date) else f"'{value}'"


def create_gold(*, spark: SparkSession, schema: str) -> None:
    """Empty Gold tables with the contract's columns and types, the metric seed
    and the as-of function from its macro."""
    spark.sql(f"CREATE DATABASE IF NOT EXISTS {schema}")
    contract = yaml.safe_load((DBT / "models/gold/schema.yml").read_text("utf-8"))
    for model in contract["models"]:
        columns = ", ".join(f"{c['name']} {c['data_type']}" for c in model["columns"])
        spark.sql(f"CREATE OR REPLACE TABLE {schema}.{model['name']} ({columns})")
    spark.read.csv(str(DBT / "seeds/dim_metric.csv"), header=True).write.mode(
        "overwrite"
    ).saveAsTable(f"{schema}.dim_metric")

    macro = (DBT / "macros/create_financials_as_of.sql").read_text("utf-8")
    create = re.search(r"create or replace function.*?(?=\s+return \{\{)", macro, re.S)
    query = re.search(
        r"macro financials_as_of\(history, as_of_date\) %}(.*?){% endmacro", macro, re.S
    )
    assert create and query
    spark.sql(
        create[0].replace("{{ target.database }}.{{ target.schema }}", schema)
        + " return "
        + query[1]
        .replace("{{ history }}", f"{schema}.fct_financials_history")
        .replace("{{ as_of_date }}", "as_of_date")
    )


def insert(*, spark: SparkSession, table: str, rows: list[dict[str, object]]) -> None:
    """Rows with the columns they name; the rest are null."""
    schema = spark.table(table).schema
    tuples = [tuple(row.get(name) for name in schema.names) for row in rows]
    assert all(set(row) <= set(schema.names) for row in rows)
    spark.createDataFrame(tuples, schema).write.insertInto(table)


def version(*, key: str, **columns: object) -> dict[str, object]:
    """A fct_financials_history row: US revenue of 2024 unless columns say else."""
    return {
        "history_key": key,
        "entity_id": US,
        "metric": "revenue",
        "period_type": "duration",
        "period_start": date(2024, 1, 1),
        "period_end": date(2024, 12, 31),
        "fiscal_year_label": 2024,
        "currency": "USD",
        "is_derived": False,
        "accession_number": f"acc-{key[0]}",
        "form_type": "10-K",
        "is_amendment": False,
        "filed_date": date(2025, 2, 1),
        "filed_date_source": "edgar_filing_date",
        "is_primary_period": True,
        "version_seq": 1,
        "value_changed": False,
        "mapping_version": 1,
        "filing_url": f"https://example.com/{key[0]}",
    } | columns


def financial_key(*, row: dict[str, object]) -> str:
    return f"{row['entity_id']}|{row['metric']}|{row['period_end']}"


@pytest.fixture(scope="module")
def gold(spark: SparkSession) -> SparkReader:
    """A US company whose 2024 revenue was amended from 100 to 110, with assets,
    a null and a supporting metric, and a Danish one whose period has no rate."""
    schema = "api_gold"
    create_gold(spark=spark, schema=schema)
    instant = {"period_type": "instant", "period_start": None}
    original = version(
        key=ORIGINAL,
        value=Decimal(100),
        fact_key="fact-1",
        taxonomy="us-gaap",
        concept="Revenues",
        mapping_id="revenue:us-gaap:Revenues",
        mapping_confidence="high",
        source_file_path="/Volumes/x/companyfacts.json",
        file_sha256="abc",
        ingest_run_id="run-1",
    )
    amended = version(
        key=AMENDED,
        value=Decimal(110),
        form_type="10-K/A",
        is_amendment=True,
        amends_accession="acc-a",
        filed_date=date(2025, 8, 1),
        version_seq=2,
        value_changed=True,
    )
    assets = version(key=ASSETS, metric="total_assets", value=Decimal(500), **instant)
    missing = version(
        key=MISSING,
        metric="operating_income",
        currency=None,
        null_reason="not_reported",
    )
    equity = version(key=EQUITY, metric="total_equity", value=Decimal(50), **instant)
    danish = version(key=DANISH, entity_id=DK, value=Decimal(700), currency="DKK")
    latest = [amended, assets, missing, equity, danish]
    originals = [original, assets, missing, equity, danish]
    rates = {AMENDED: Decimal("1.10"), ASSETS: Decimal("1.25"), EQUITY: Decimal("1.25")}
    tables: dict[str, list[dict[str, object]]] = {
        "dim_company": [
            {"entity_id": US, "name": "Example Corp", "country": "US"},
            {"entity_id": DK, "name": "Ex. Eksempel A/S", "country": "DK"},
        ],
        "fct_financials_history": [original, *latest],
        "fct_financials": [
            row | {"financial_key": financial_key(row=row)} for row in latest
        ],
        "fct_financials_original": originals,
        "dim_mapping": [
            {
                "mapping_id": "revenue:us-gaap:Revenues",
                "mapping_version": v,
                "mapping_rationale": f"Because, v{v}",
            }
            for v in (1, 2)
        ],
        "rpt_mapping_coverage": [
            {
                "entity_id": US,
                "metric": metric,
                "fiscal_year_label": 2024,
                "period_end": end,
                "coverage_status": status,
                "null_reason": reason,
                "filled_later": False,
                "concept_changed": False,
            }
            for metric, end, status, reason in (
                ("revenue", date(2024, 12, 31), "reported", None),
                ("operating_income", date(2024, 12, 31), "null", "not_reported"),
                ("total_equity", date(2024, 12, 31), "reported", None),
                # An earlier year with the same label, before a change of year end.
                ("revenue", date(2024, 6, 30), "null", "not_reported"),
            )
        ],
        "mart_company_comparison": [
            {
                name: row.get(name)
                for name in (
                    "entity_id",
                    "metric",
                    "period_type",
                    "period_start",
                    "period_end",
                    "fiscal_year_label",
                    "value",
                    "currency",
                    "null_reason",
                    "accession_number",
                    "filed_date",
                    "filing_url",
                )
            }
            | {
                "financial_key": financial_key(row=row),
                "is_revised": row is amended,
                "eur_rate": rates.get(str(row["history_key"])),
            }
            for row in latest
        ],
    }
    for table, rows in tables.items():
        insert(spark=spark, table=f"{schema}.{table}", rows=rows)
    return SparkReader(spark=spark)


@pytest.fixture(scope="module")
def postgres(gold: SparkReader) -> PostgresClient:
    """The same Gold, copied by the sync."""
    assert POSTGRES_URL is not None
    client = PostgresClient(url=POSTGRES_URL)
    rows = GoldSync(
        source=gold, source_schema=SPARK_GOLD, target=client, schema="api_gold"
    ).run()
    assert rows["fct_financials_history"] == 6
    return client


@pytest.fixture(
    scope="module", params=["spark", pytest.param("postgres", marks=needs_postgres)]
)
def repository(request: pytest.FixtureRequest, gold: SparkReader) -> GoldRepository:
    """The queries mean the same on both engines, so each test runs on both."""
    if request.param == "spark":
        return GoldRepository(reader=gold, gold=SPARK_GOLD)
    return GoldRepository(reader=request.getfixturevalue("postgres"), gold="api_gold")


def financials(
    *,
    repository: GoldRepository,
    metrics: tuple[CanonicalMetric, ...] = (),
    as_of: date | None = None,
    currency: CurrencyChoice = CurrencyChoice.REPORTING,
    company_id: str = US,
    from_year: int | None = None,
    to_year: int | None = None,
) -> dict[str, FinancialValue]:
    values = repository.financials(
        company_id=company_id,
        metrics=metrics,
        from_year=from_year,
        to_year=to_year,
        as_of=as_of,
        currency=currency,
    )
    assert len({v.metric for v in values}) == len(values)
    return {v.metric.value: v for v in values}


def test_companies(repository: GoldRepository) -> None:
    # By bytes: a language's rules would skip the full stop.
    assert [c.name for c in repository.companies()] == [
        "Ex. Eksempel A/S",
        "Example Corp",
    ]


def test_latest_values_with_the_original_and_explained_nulls(
    repository: GoldRepository,
) -> None:
    values = financials(repository=repository)

    # total_equity is a supporting metric: only when asked for.
    assert set(values) == {"revenue", "total_assets", "operating_income"}
    revenue = values["revenue"]
    assert (revenue.value, revenue.original_value) == (D110, D100)
    assert (revenue.is_revised, revenue.fact_id) == (True, AMENDED)
    assert not values["total_assets"].is_revised
    assert values["operating_income"].value is None
    assert values["operating_income"].null_reason == "not_reported"


def test_as_of_gives_what_was_public_then(repository: GoldRepository) -> None:
    revenue = CanonicalMetric.REVENUE
    between = financials(
        repository=repository, metrics=(revenue,), as_of=date(2025, 7, 31)
    )["revenue"]
    amendment_day = financials(
        repository=repository, metrics=(revenue,), as_of=date(2025, 8, 1)
    )["revenue"]

    assert (between.value, between.is_revised, between.fact_id) == (
        D100,
        False,
        ORIGINAL,
    )
    assert (amendment_day.value, amendment_day.is_revised) == (D110, True)
    assert financials(repository=repository, as_of=date(2025, 1, 31)) == {}


def test_eur_converts_the_value_and_the_original_at_one_rate(
    repository: GoldRepository,
) -> None:
    values = financials(repository=repository, currency=CurrencyChoice.EUR)

    revenue = values["revenue"]
    assert (revenue.value, revenue.currency) == (D100, "EUR")
    assert revenue.original_value == Decimal("90.91")
    assert values["total_assets"].value == 400
    assert values["operating_income"].null_reason == "not_reported"
    assert values["operating_income"].currency is None


def test_eur_without_a_rate_is_a_null_with_its_reason(
    repository: GoldRepository,
) -> None:
    value = financials(
        repository=repository, company_id=DK, currency=CurrencyChoice.EUR
    )["revenue"]

    assert (value.value, value.null_reason) == (None, "no_exchange_rate")


def test_filters_by_metric_and_year(repository: GoldRepository) -> None:
    equity = (CanonicalMetric.TOTAL_EQUITY,)

    assert set(financials(repository=repository, metrics=equity)) == {"total_equity"}
    assert financials(repository=repository, from_year=2025) == {}
    assert financials(repository=repository, to_year=2023) == {}
    assert financials(repository=repository, from_year=2024, to_year=2024)


def test_compare_companies_in_each_currency(repository: GoldRepository) -> None:
    def revenue(*, currency: CurrencyChoice) -> list[tuple[object, ...]]:
        values = repository.compare(
            company_ids=[US, DK],
            metrics=[CanonicalMetric.REVENUE],
            from_year=None,
            to_year=None,
            currency=currency,
        )
        assert [v.fact_id for v in values] == [AMENDED, DANISH]
        return [(v.company_id, v.value, v.currency, v.null_reason) for v in values]

    assert revenue(currency=CurrencyChoice.REPORTING) == [
        (US, 110, "USD", None),
        (DK, 700, "DKK", None),
    ]
    assert revenue(currency=CurrencyChoice.EUR) == [
        (US, 100, "EUR", None),
        (DK, None, "EUR", "no_exchange_rate"),
    ]


def test_lineage_from_the_value_to_the_file(repository: GoldRepository) -> None:
    lineage = repository.lineage(fact_id=ORIGINAL)

    assert lineage.company.name == "Example Corp"
    assert (lineage.value.value, lineage.value.version) == (D100, 1)
    assert lineage.mapping.mapping_id == "revenue:us-gaap:Revenues"
    assert lineage.mapping.rationale == "Because, v1"
    assert lineage.fact is not None and lineage.fact.concept == "Revenues"
    assert lineage.filing.url == "https://example.com/a"
    assert lineage.file is not None and lineage.file.sha256 == "abc"


def test_lineage_of_a_null_has_a_filing_but_no_fact(
    repository: GoldRepository,
) -> None:
    lineage = repository.lineage(fact_id=MISSING)

    assert (lineage.fact, lineage.file) == (None, None)
    assert lineage.filing.accession_number == "acc-d"
    with pytest.raises(UnknownFactError):
        repository.lineage(fact_id="0" * 64)


def test_history_has_every_version_oldest_first(repository: GoldRepository) -> None:
    versions = repository.history(
        company_id=US,
        metrics=[CanonicalMetric.REVENUE],
        from_year=2024,
        to_year=None,
    )

    assert [(v.version, v.value, v.value_changed) for v in versions] == [
        (1, D100, False),
        (2, D110, True),
    ]
    assert [v.is_amendment for v in versions] == [False, True]


def test_coverage_of_the_core_metrics_in_the_later_of_two_years_with_one_label(
    repository: GoldRepository,
) -> None:
    cells = repository.coverage(metrics=[], from_year=None, to_year=None)

    assert [(c.metric, c.status, c.null_reason) for c in cells] == [
        ("operating_income", "null", "not_reported"),
        ("revenue", "reported", None),
    ]


def test_metrics_in_statement_order(repository: GoldRepository) -> None:
    metrics = repository.metrics()

    assert [m.metric for m in metrics] == list(CanonicalMetric)
    assert metrics[0].role == "core"


@needs_postgres
def test_a_failed_sync_leaves_the_old_copy(postgres: PostgresClient) -> None:
    with pytest.raises(PostgresError, match="no_such_column"):
        postgres.replace_schema(
            schema="api_gold",
            statements=["CREATE TABLE t (a int)"],
            loads=[TableLoad(table="t", columns=["no_such_column"], rows=[(1,)])],
        )

    assert postgres.query(
        statement="SELECT count(*) AS n FROM api_gold.dim_company", parameters={}
    ) == [{"n": 2}]


@needs_postgres
def test_postgres_queries_cannot_write(postgres: PostgresClient) -> None:
    with pytest.raises(PostgresError, match="read-only"):
        postgres.query(
            statement="DELETE FROM api_gold.dim_mapping RETURNING 1 AS x",
            parameters={},
        )
