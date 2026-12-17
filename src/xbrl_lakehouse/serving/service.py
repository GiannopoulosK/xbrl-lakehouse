import logging

from xbrl_lakehouse.integrations.postgres.schemas import TableLoad
from xbrl_lakehouse.serving.errors import EmptyGoldTableError
from xbrl_lakehouse.serving.protocols import GoldSource, ServingDatabase
from xbrl_lakehouse.serving.tables import ServingSql, ServingTable

logger = logging.getLogger(__name__)


class GoldSync:
    """Copies the Gold tables the API reads into Postgres (ADR 22). Always all of
    them: Gold is small, and dbt rebuilds it whole.

    Gold's tables are read one after another, so do not run it while the pipeline
    does. A copy that mixes two builds usually breaks a foreign key and is undone.
    """

    SCHEMA = "gold"

    def __init__(
        self,
        *,
        source: GoldSource,
        source_schema: str,
        target: ServingDatabase,
        schema: str = SCHEMA,
    ) -> None:
        """source_schema is Gold as its SQL names it, quoted: `catalog`.`gold`."""
        self._source = source
        self._source_schema = source_schema
        self._target = target
        self._schema = schema

    def run(self) -> dict[str, int]:
        """Replaces the copy and returns the rows of each table. Reads everything
        before it writes, so the old copy serves until the new one is complete."""
        loads = [self._read(table=table) for table in ServingSql.TABLES]
        self._target.replace_schema(
            schema=self._schema,
            statements=ServingSql.statements(),
            loads=loads,
        )
        return {load.table: len(load.rows) for load in loads}

    def _read(self, *, table: ServingTable) -> TableLoad:
        columns = list(table.columns)
        rows = self._source.query(
            statement=f"SELECT {', '.join(columns)}"
            f" FROM {self._source_schema}.{table.name}",
            parameters={},
        )
        if not rows:
            raise EmptyGoldTableError(f"{self._source_schema}.{table.name} is empty")
        logger.info("Read %s: %d rows", table.name, len(rows))
        return TableLoad(
            table=table.name,
            columns=columns,
            rows=[tuple(row[c] for c in columns) for row in rows],
        )
