from collections.abc import Iterable

from xbrl_lakehouse.quality.protocols import SqlWarehouse
from xbrl_lakehouse.quality.schemas import ChecksumSnapshot, TableChecksum


class TableChecksums:
    """Row counts and checksums of every table and view in some schemas, for the
    idempotency check (validation criterion 3): two runs on the same input must
    leave Silver and Gold unchanged.

    A table's checksum is the sum of xxhash64 over each row as JSON, so it does
    not depend on row order. Columns that record when a row was written
    (SKIPPED_COLUMNS) are left out: a run that changes nothing may still
    rewrite them.
    """

    SKIPPED_COLUMNS = frozenset({"updated_at", "loaded_at"})

    def __init__(self, *, warehouse: SqlWarehouse, warehouse_id: str) -> None:
        self._warehouse = warehouse
        self._warehouse_id = warehouse_id

    def snapshot(self, *, catalog: str, schemas: Iterable[str]) -> ChecksumSnapshot:
        listed = ", ".join(self.literal(value=s) for s in schemas)
        columns = self._query(
            statement=(
                "select table_schema, table_name, column_name"
                f" from {self.identifier(name=catalog)}.information_schema.columns"
                f" where table_schema in ({listed})"
                " order by table_schema, table_name, ordinal_position"
            )
        )
        tables: dict[str, list[str]] = {}
        for schema, table, column in columns:
            if schema is None or table is None or column is None:
                continue
            columns_of = tables.setdefault(f"{schema}.{table}", [])
            if column not in self.SKIPPED_COLUMNS:
                columns_of.append(column)
        checksums: dict[str, TableChecksum] = {}
        for name, names in tables.items():
            schema, table = name.split(".", 1)
            full_name = ".".join(
                self.identifier(name=n) for n in (catalog, schema, table)
            )
            row = self._query(
                statement=self.checksum_sql(table=full_name, columns=names)
            )
            count, checksum = row[0]
            checksums[name] = TableChecksum(
                rows=int(count or 0), checksum=checksum or "0"
            )
        return ChecksumSnapshot(tables=checksums)

    @staticmethod
    def checksum_sql(*, table: str, columns: Iterable[str]) -> str:
        fields = ", ".join(TableChecksums.identifier(name=c) for c in columns)
        row_hash = f"cast(xxhash64(to_json(struct({fields}))) as decimal(38, 0))"
        return (
            f"select count(*), cast(coalesce(sum({row_hash}), 0) as string)"
            f" from {table}"
        )

    @staticmethod
    def identifier(*, name: str) -> str:
        return "`" + name.replace("`", "``") + "`"

    @staticmethod
    def literal(*, value: str) -> str:
        return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"

    def _query(self, *, statement: str) -> list[list[str | None]]:
        return self._warehouse.execute_sql(
            warehouse_id=self._warehouse_id, statement=statement
        )
