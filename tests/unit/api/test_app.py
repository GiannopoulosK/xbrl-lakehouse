from collections.abc import Mapping
from datetime import date

import pytest
from fastapi.testclient import TestClient

from xbrl_lakehouse.api.app import ApiApp
from xbrl_lakehouse.api.settings import ApiSettings
from xbrl_lakehouse.integrations.databricks.errors import DatabricksSqlError

APPLE = "0000320193"
NOVO = "549300DAQ1CVT6CXN342"


class FakeWarehouse:
    """Knows two companies and no values. What the SQL returns is tested on Spark
    (tests/spark/test_api_queries.py)."""

    def __init__(self) -> None:
        self.queries: list[tuple[str, dict[str, str | int | date]]] = []
        self.down = False

    def query(
        self, *, statement: str, parameters: Mapping[str, str | int | date]
    ) -> list[dict[str, object]]:
        if self.down:
            raise DatabricksSqlError("secret detail")
        self.queries.append((statement, dict(parameters)))
        if "dim_company" not in statement:
            return []
        return [
            {
                "id": company_id,
                "name": name,
                "filer_name": name.upper(),
                "ticker": ticker,
                "country": country,
                "reporting_standard": standard,
                "fiscal_year_end": "1231",
                "industry": None,
            }
            for company_id, name, ticker, country, standard in (
                (APPLE, "Apple Inc.", "AAPL", "US", "us-gaap"),
                (NOVO, "Novo Nordisk A/S", "NOVO B", "DK", "ifrs-full"),
            )
        ]


@pytest.fixture
def warehouse() -> FakeWarehouse:
    return FakeWarehouse()


@pytest.fixture
def client(warehouse: FakeWarehouse) -> TestClient:
    settings = ApiSettings(catalog="c", gold_schema="g", warehouse_id="w")
    return TestClient(ApiApp.build(settings=settings, warehouse=warehouse))


@pytest.mark.parametrize(
    ("query", "ids"),
    [
        ("", [APPLE, NOVO]),
        ("?country=DK", [NOVO]),
        ("?reporting_standard=us-gaap", [APPLE]),
        ("?country=DK&reporting_standard=us-gaap", []),
    ],
)
def test_companies_filters(client: TestClient, query: str, ids: list[str]) -> None:
    response = client.get(f"/companies{query}")

    assert response.status_code == 200
    assert [c["id"] for c in response.json()] == ids


def test_caller_values_are_bound_not_put_into_the_sql(
    client: TestClient, warehouse: FakeWarehouse
) -> None:
    response = client.get(
        f"/companies/{APPLE}/financials?metric=revenue&metric=cash"
        "&from=2020&to=2024&as_of=2025-06-30&currency=EUR"
    )

    assert response.status_code == 200
    statement, parameters = warehouse.queries[-1]
    assert parameters == {
        "company": APPLE,
        "metric_0": "revenue",
        "metric_1": "cash",
        "from_year": 2020,
        "to_year": 2024,
        "as_of": date(2025, 6, 30),
    }
    for value in (APPLE, "revenue", "2020", "2024", "2025"):
        assert value not in statement


@pytest.mark.parametrize(
    "path",
    [
        "/companies/AAPL/financials",
        f"/companies/{APPLE}/financials?metric=ebitda",
        f"/companies/{APPLE}/financials?from=2024&to=2020",
        f"/companies/{APPLE}/financials?as_of=yesterday",
        f"/companies/{APPLE}/financials?currency=GBP",
        f"/compare?company={APPLE}",
        "/facts/1%20OR%201=1/lineage",
        f"/companies/{APPLE}/history?from=2024&to=2020",
        "/coverage?metric=ebitda",
    ],
)
def test_bad_requests_never_reach_the_warehouse(
    client: TestClient, warehouse: FakeWarehouse, path: str
) -> None:
    assert client.get(path).status_code == 422
    assert warehouse.queries == []


@pytest.mark.parametrize(
    "path",
    [
        "/companies/0000000001/financials",
        "/companies/0000000001/history",
        f"/compare?company={APPLE}&company=0000000001",
        f"/facts/{'0' * 64}/lineage",
    ],
)
def test_unknown_ids_are_not_found(client: TestClient, path: str) -> None:
    response = client.get(path)

    assert response.status_code == 404
    assert "no " in response.json()["detail"]


def test_a_failed_query_is_503_without_its_reason(
    client: TestClient, warehouse: FakeWarehouse
) -> None:
    warehouse.down = True
    response = client.get("/companies")

    assert response.status_code == 503
    assert "secret" not in response.text


def test_health_asks_the_warehouse_every_time(
    client: TestClient, warehouse: FakeWarehouse
) -> None:
    assert client.get("/health").json() == {"status": "ok", "warehouse": "reachable"}
    warehouse.down = True
    response = client.get("/health")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "warehouse": "unreachable"}


def test_openapi_describes_every_endpoint(client: TestClient) -> None:
    assert set(client.get("/openapi.json").json()["paths"]) == {
        "/health",
        "/companies",
        "/companies/{company_id}/financials",
        "/companies/{company_id}/history",
        "/compare",
        "/coverage",
        "/metrics",
        "/facts/{fact_id}/lineage",
    }
