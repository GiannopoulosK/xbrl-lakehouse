from collections.abc import Callable, Mapping
from contextlib import closing
from datetime import date

from databricks import sql
from databricks.sql.client import Connection
from databricks.sql.exc import Error

from xbrl_lakehouse.integrations.databricks.errors import DatabricksSqlError
from xbrl_lakehouse.integrations.databricks.settings import DatabricksSettings


class DatabricksSqlClient:
    """Parameterised queries on a SQL warehouse, with typed values back (the SQL
    connector). DatabricksClient.execute_sql runs a statement as it is and returns
    text; it needs no connector.

    Each query opens a connection of its own: connections are not thread-safe, and
    an idle one expires. Opening takes about 0.25 s once the warehouse runs.
    """

    # How long the connector retries while a stopped warehouse starts. Its default,
    # 15 minutes, would hold a web request for as long.
    RETRY_SECONDS = 60

    def __init__(self, *, connect: Callable[[], Connection]) -> None:
        self._connect = connect

    @classmethod
    def from_settings(
        cls, *, settings: DatabricksSettings, warehouse_id: str
    ) -> "DatabricksSqlClient":
        def connect() -> Connection:
            return sql.connect(
                server_hostname=settings.host.removeprefix("https://").rstrip("/"),
                http_path=f"/sql/1.0/warehouses/{warehouse_id}",
                access_token=settings.token.get_secret_value(),
                enable_telemetry=False,
                _retry_stop_after_attempts_duration=cls.RETRY_SECONDS,
            )

        return cls(connect=connect)

    def query(
        self, *, statement: str, parameters: Mapping[str, str | int | date]
    ) -> list[dict[str, object]]:
        """The rows of one query, by column name. `:name` in the statement takes
        its value from parameters, which the warehouse binds. Raises
        DatabricksSqlError if the query or the connection fails."""
        try:
            with (
                closing(self._connect()) as connection,
                closing(connection.cursor()) as cursor,
            ):
                cursor.execute(statement, dict(parameters))
                return [row.asDict() for row in cursor.fetchall()]
        except Error as exc:
            raise DatabricksSqlError(f"{type(exc).__name__}: {exc}") from exc
