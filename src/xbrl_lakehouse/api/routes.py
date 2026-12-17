from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Path, Query, Response, status

from xbrl_lakehouse.api.protocols import GoldReader
from xbrl_lakehouse.api.repository import GoldRepository
from xbrl_lakehouse.api.schemas import (
    Company,
    CompanyId,
    Comparison,
    CoverageCell,
    CurrencyChoice,
    ErrorResponse,
    Financials,
    Health,
    History,
    Lineage,
    Metric,
)
from xbrl_lakehouse.common.schemas import CanonicalMetric
from xbrl_lakehouse.integrations.databricks.errors import DatabricksError
from xbrl_lakehouse.integrations.postgres.errors import PostgresError

Metrics = Annotated[
    list[CanonicalMetric],
    Query(description="Repeatable. Default: the six core metrics"),
]
FromYear = Annotated[
    int | None, Query(alias="from", description="First fiscal year", ge=1990, le=2100)
]
ToYear = Annotated[
    int | None, Query(alias="to", description="Last fiscal year", ge=1990, le=2100)
]


class ApiRoutes:
    """The endpoints. Plain (not async) methods: FastAPI runs each in a worker
    thread, as a query blocks."""

    NOT_FOUND: dict[int | str, dict[str, object]] = {404: {"model": ErrorResponse}}

    def __init__(self, *, repository: GoldRepository, reader: GoldReader) -> None:
        self._repository = repository
        # Not cached, for /health.
        self._reader = reader

    def router(self) -> APIRouter:
        router = APIRouter()
        router.add_api_route("/health", self.health, tags=["health"])
        router.add_api_route("/companies", self.companies, tags=["companies"])
        router.add_api_route(
            "/companies/{company_id}/financials",
            self.financials,
            tags=["companies"],
            responses=self.NOT_FOUND,
        )
        router.add_api_route(
            "/companies/{company_id}/history",
            self.history,
            tags=["companies"],
            responses=self.NOT_FOUND,
        )
        router.add_api_route("/metrics", self.metrics, tags=["reference"])
        router.add_api_route("/coverage", self.coverage, tags=["reference"])
        router.add_api_route(
            "/compare", self.compare, tags=["companies"], responses=self.NOT_FOUND
        )
        router.add_api_route(
            "/facts/{fact_id}/lineage",
            self.lineage,
            tags=["lineage"],
            responses=self.NOT_FOUND,
        )
        return router

    def health(self, *, response: Response) -> Health:
        """Whether the API can query Gold; 503 if not. It wakes a stopped warehouse
        or database, so do not poll it."""
        try:
            self._reader.query(statement="SELECT 1", parameters={})
        except (DatabricksError, PostgresError):
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
            return Health(status="unavailable", database="unreachable")
        return Health(status="ok", database="reachable")

    def companies(
        self,
        *,
        country: Annotated[
            str | None, Query(pattern="^[A-Z]{2}$", description="ISO 3166 alpha-2")
        ] = None,
        reporting_standard: Annotated[
            str | None, Query(description="us-gaap or ifrs-full")
        ] = None,
    ) -> list[Company]:
        """The companies covered, by name."""
        return [
            company
            for company in self._repository.companies()
            if country in (None, company.country)
            and reporting_standard in (None, company.reporting_standard)
        ]

    def financials(
        self,
        *,
        company_id: Annotated[CompanyId, Path()],
        metric: Metrics = [],  # noqa: B006  (FastAPI copies a default)
        from_year: FromYear = None,
        to_year: ToYear = None,
        as_of: Annotated[
            date | None,
            Query(description="Values as known on this date. Default: the latest"),
        ] = None,
        currency: CurrencyChoice = CurrencyChoice.REPORTING,
    ) -> Financials:
        """One company's metrics by fiscal year. A null value says why."""
        self._check_years(from_year=from_year, to_year=to_year)
        return Financials(
            company=self._repository.company(company_id=company_id),
            as_of=as_of,
            values=self._repository.financials(
                company_id=company_id,
                metrics=metric,
                from_year=from_year,
                to_year=to_year,
                as_of=as_of,
                currency=currency,
            ),
        )

    def history(
        self,
        *,
        company_id: Annotated[CompanyId, Path()],
        metric: Metrics = [],  # noqa: B006  (FastAPI copies a default)
        from_year: FromYear = None,
        to_year: ToYear = None,
    ) -> History:
        """Every filed version of one company's values, oldest first, in the
        reporting currency."""
        self._check_years(from_year=from_year, to_year=to_year)
        return History(
            company=self._repository.company(company_id=company_id),
            versions=self._repository.history(
                company_id=company_id,
                metrics=metric,
                from_year=from_year,
                to_year=to_year,
            ),
        )

    def metrics(self) -> list[Metric]:
        """The metrics and what each one measures."""
        return self._repository.metrics()

    def coverage(
        self,
        *,
        metric: Metrics = [],  # noqa: B006  (FastAPI copies a default)
        from_year: FromYear = None,
        to_year: ToYear = None,
    ) -> list[CoverageCell]:
        """How each company's own annual report gave each metric: reported, derived,
        or null and why."""
        self._check_years(from_year=from_year, to_year=to_year)
        return self._repository.coverage(
            metrics=metric, from_year=from_year, to_year=to_year
        )

    def compare(
        self,
        *,
        company: Annotated[
            list[CompanyId],
            Query(min_length=2, max_length=10, description="Repeat for each company"),
        ],
        metric: Metrics = [],  # noqa: B006  (FastAPI copies a default)
        from_year: FromYear = None,
        to_year: ToYear = None,
        currency: CurrencyChoice = CurrencyChoice.EUR,
    ) -> Comparison:
        """The latest values of several companies, in EUR unless asked otherwise."""
        self._check_years(from_year=from_year, to_year=to_year)
        ids = list(dict.fromkeys(company))
        return Comparison(
            companies=[self._repository.company(company_id=i) for i in ids],
            values=self._repository.compare(
                company_ids=ids,
                metrics=metric,
                from_year=from_year,
                to_year=to_year,
                currency=currency,
            ),
        )

    def lineage(
        self,
        *,
        fact_id: Annotated[
            str, Path(pattern="^[0-9a-f]{64}$", description="fact_id of a value")
        ],
    ) -> Lineage:
        """One value back to the filing and the downloaded file it came from."""
        return self._repository.lineage(fact_id=fact_id)

    @staticmethod
    def _check_years(*, from_year: int | None, to_year: int | None) -> None:
        if from_year is not None and to_year is not None and from_year > to_year:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="from is after to",
            )
