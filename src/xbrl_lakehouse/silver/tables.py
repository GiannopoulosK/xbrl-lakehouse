from collections.abc import Sequence

from xbrl_lakehouse.common.tables import TableDefinition


class SilverTable(TableDefinition):
    """A Silver table: its DDL file (silver/sql/<name>.sql), its merge key, and the
    columns that another step fills.

    The merge reads the column list from the table itself, so the DDL file stays
    the one definition of the columns.
    """

    # Columns every Silver row carries: where it came from and which pipeline
    # version produced it. A change in these alone is not a change in the data.
    PROVENANCE = (
        "source_file_path",
        "file_sha256",
        "ingest_run_id",
        "pipeline_version",
        "updated_at",
    )

    def __init__(
        self, name: str, key: tuple[str, ...], derived: tuple[str, ...] = ()
    ) -> None:
        super().__init__("xbrl_lakehouse.silver", name)
        self.key = key
        # Filled by a later step, not by the merge, so the merge leaves them alone.
        self.derived = derived

    def written_columns(self, columns: Sequence[str]) -> list[str]:
        """Columns the merge writes: all but the derived ones."""
        return [c for c in columns if c not in self.derived]

    def data_columns(self, columns: Sequence[str]) -> list[str]:
        """Columns compared to decide whether a row changed."""
        skip = set(self.key) | set(self.PROVENANCE) | set(self.derived)
        return [c for c in columns if c not in skip]

    def merge_statement(
        self, full_name: str, source: str, columns: Sequence[str]
    ) -> str:
        """Insert new keys. Update a row only when the source file is newer than
        the one the row came from and the data differs, so replaying a file, or
        loading an unchanged newer copy, changes nothing.

        `columns` are the target table's columns, in order.
        """
        written = self.written_columns(columns)
        on = " AND ".join(f"t.`{c}` = s.`{c}`" for c in self.key)
        unchanged = " AND ".join(
            f"t.`{c}` <=> s.`{c}`" for c in self.data_columns(columns)
        )
        updates = ", ".join(f"`{c}` = s.`{c}`" for c in written if c not in self.key)
        inserted = ", ".join(f"`{c}`" for c in written)
        values = ", ".join(f"s.`{c}`" for c in written)
        return (
            f"MERGE INTO {full_name} AS t\nUSING {source} AS s\nON {on}\n"
            f"WHEN MATCHED AND s.ingest_run_id > t.ingest_run_id"
            f" AND NOT ({unchanged})\n  THEN UPDATE SET {updates}\n"
            f"WHEN NOT MATCHED\n  THEN INSERT ({inserted}) VALUES ({values})"
        )


FILINGS = SilverTable(
    "filings",
    key=("pipeline_version", "entity_id", "accession_number"),
    derived=("amends_accession",),
)
ENTITIES = SilverTable("entities", key=("pipeline_version", "entity_id"))
