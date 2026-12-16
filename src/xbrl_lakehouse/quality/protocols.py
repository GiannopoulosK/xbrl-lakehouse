from typing import Protocol


class SqlWarehouse(Protocol):
    """Runs SQL on a warehouse. DatabricksClient provides it."""

    def execute_sql(
        self, *, warehouse_id: str, statement: str
    ) -> list[list[str | None]]: ...
