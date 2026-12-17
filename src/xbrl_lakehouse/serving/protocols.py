from collections.abc import Mapping, Sequence
from datetime import date
from typing import Protocol

from xbrl_lakehouse.integrations.postgres.schemas import TableLoad


class GoldSource(Protocol):
    """Reads Gold. DatabricksSqlClient provides it."""

    def query(
        self, *, statement: str, parameters: Mapping[str, str | int | date]
    ) -> list[dict[str, object]]: ...


class ServingDatabase(Protocol):
    """Takes the copy. PostgresClient provides it."""

    def replace_schema(
        self, *, schema: str, statements: Sequence[str], loads: Sequence[TableLoad]
    ) -> None: ...
