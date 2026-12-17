import logging

from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from xbrl_lakehouse.api.cache import CachedReader
from xbrl_lakehouse.api.errors import UnknownCompanyError, UnknownFactError
from xbrl_lakehouse.api.protocols import GoldReader
from xbrl_lakehouse.api.repository import GoldRepository
from xbrl_lakehouse.api.routes import ApiRoutes
from xbrl_lakehouse.api.settings import ApiSettings
from xbrl_lakehouse.api.site import WebSite
from xbrl_lakehouse.common.logs import Logs
from xbrl_lakehouse.integrations.databricks.errors import DatabricksError
from xbrl_lakehouse.integrations.postgres.client import PostgresClient
from xbrl_lakehouse.integrations.postgres.errors import PostgresError

logger = logging.getLogger(__name__)


class ApiApp:
    """Builds the FastAPI application (ADR 20). `make api` serves it."""

    @staticmethod
    def create() -> FastAPI:
        """The application the environment describes: the factory uvicorn calls."""
        Logs.configure(chatty=(*Logs.CHATTY, "databricks"))
        settings = ApiSettings()
        api = ApiApp.build(settings=settings, reader=ApiApp.reader(settings=settings))
        if settings.web_dir is None:
            return api
        return WebSite(api=api, files=settings.web_dir).build()

    @staticmethod
    def reader(*, settings: ApiSettings) -> GoldReader:
        if settings.database_url is not None:
            return PostgresClient(url=settings.database_url.get_secret_value())
        assert settings.warehouse_id is not None  # ApiSettings checks it
        # Imported here: the deployed image does not have the SQL connector.
        from xbrl_lakehouse.integrations.databricks.settings import DatabricksSettings
        from xbrl_lakehouse.integrations.databricks.sql_client import (
            DatabricksSqlClient,
        )

        return DatabricksSqlClient.from_settings(
            settings=DatabricksSettings(), warehouse_id=settings.warehouse_id
        )

    @staticmethod
    def build(*, settings: ApiSettings, reader: GoldReader) -> FastAPI:
        app = FastAPI(
            title="XBRL lakehouse",
            description=(
                "Comparable metrics from SEC EDGAR and ESEF filings, with every "
                "reported version. Read-only."
            ),
        )
        routes = ApiRoutes(
            repository=GoldRepository(
                reader=CachedReader(reader=reader, seconds=settings.cache_seconds),
                gold=settings.gold,
            ),
            reader=reader,
        )
        app.include_router(routes.router())
        app.add_exception_handler(UnknownCompanyError, ApiApp.not_found)
        app.add_exception_handler(UnknownFactError, ApiApp.not_found)
        app.add_exception_handler(DatabricksError, ApiApp.unavailable)
        app.add_exception_handler(PostgresError, ApiApp.unavailable)
        return app

    @staticmethod
    def not_found(_request: Request, exc: Exception, /) -> JSONResponse:
        """Positional only: Starlette calls it with the request and the error."""
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND, content={"detail": str(exc)}
        )

    @staticmethod
    def unavailable(_request: Request, exc: Exception, /) -> JSONResponse:
        """A failed query. The reason is logged, not sent: it can quote the SQL.
        Positional only: Starlette calls it with the request and the error."""
        logger.error("query failed: %s", exc)
        return JSONResponse(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            content={"detail": "The data is not available right now. Try again."},
        )
