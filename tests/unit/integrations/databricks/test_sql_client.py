from collections.abc import Callable
from typing import cast

import pytest
from databricks.sql.client import Connection
from databricks.sql.exc import Error
from databricks.sql.types import Row

from xbrl_lakehouse.integrations.databricks.errors import DatabricksSqlError
from xbrl_lakehouse.integrations.databricks.sql_client import DatabricksSqlClient


class FakeConnection:
    """A connection that is its own cursor."""

    def __init__(self, *, error: Exception | None = None) -> None:
        self._error = error
        self.executed: list[tuple[str, dict[str, object]]] = []
        self.closed = 0

    def cursor(self) -> "FakeConnection":
        return self

    def execute(self, statement: str, parameters: dict[str, object], /) -> None:
        """Positional only, as the connector's cursor is called."""
        if self._error is not None:
            raise self._error
        self.executed.append((statement, parameters))

    def fetchall(self) -> list[Row]:
        return [Row(a=1, b=None)]

    def close(self) -> None:
        self.closed += 1


def connector_error(*, message: str) -> Exception:
    # The connector's errors have no type hints.
    error: Callable[[str], Exception] = Error
    return error(message)


def client_over(*, connection: FakeConnection) -> DatabricksSqlClient:
    return DatabricksSqlClient(connect=lambda: cast(Connection, connection))


def test_query_returns_rows_by_column_and_closes() -> None:
    connection = FakeConnection()

    rows = client_over(connection=connection).query(
        statement="select :x", parameters={"x": 1}
    )

    assert rows == [{"a": 1, "b": None}]
    assert connection.executed == [("select :x", {"x": 1})]
    assert connection.closed == 2


def test_a_failed_query_raises_our_error_and_closes() -> None:
    connection = FakeConnection(error=connector_error(message="no such table"))

    with pytest.raises(DatabricksSqlError, match="no such table"):
        client_over(connection=connection).query(statement="q", parameters={})
    assert connection.closed == 2


def test_a_failed_connection_raises_our_error() -> None:
    def connect() -> Connection:
        raise connector_error(message="unreachable")

    with pytest.raises(DatabricksSqlError, match="unreachable"):
        DatabricksSqlClient(connect=connect).query(statement="q", parameters={})
