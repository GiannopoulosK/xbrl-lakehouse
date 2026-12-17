from collections.abc import Mapping
from datetime import date
from typing import Protocol


class GoldReader(Protocol):
    """Runs a parameterised query and returns its rows by column name.
    DatabricksSqlClient and PostgresClient provide it, and CachedReader around either."""

    def query(
        self, *, statement: str, parameters: Mapping[str, str | int | date]
    ) -> list[dict[str, object]]: ...
