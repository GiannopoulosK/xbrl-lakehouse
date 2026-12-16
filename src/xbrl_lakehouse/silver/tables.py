from collections.abc import Sequence

from pyspark.sql import DataFrame, Window, functions as sf
from pyspark.sql.types import MapType

from xbrl_lakehouse.common.tables import TableDefinition


class SilverTable(TableDefinition):
    """A Silver table: its DDL file (silver/sql/<name>.sql), its merge key, the
    columns that another step fills, and how the merge treats an existing key.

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
        self,
        *,
        name: str,
        key: tuple[str, ...],
        derived: tuple[str, ...] = (),
        insert_only: bool = False,
    ) -> None:
        super().__init__(package="xbrl_lakehouse.silver", name=name)
        self.key = key
        # Filled by a later step, not by the merge, so the merge leaves them alone.
        self.derived = derived
        # An existing key is never updated: its first row stands.
        self.insert_only = insert_only

    def written_columns(self, *, columns: Sequence[str]) -> list[str]:
        """Columns the merge writes: all but the derived ones."""
        return [c for c in columns if c not in self.derived]

    def data_columns(self, *, columns: Sequence[str]) -> list[str]:
        """Columns compared to decide whether a row changed."""
        skip = set(self.key) | set(self.PROVENANCE) | set(self.derived)
        return [c for c in columns if c not in skip]

    def one_per_key(self, *, rows: DataFrame) -> DataFrame:
        """One row per key, as the merge requires of its source.

        A table that updates keeps the row from the newest file, as the merge
        would. An insert-only table keeps the one from the oldest file, as if the
        files had arrived one at a time. Run IDs start with their UTC start time,
        so they sort in run order.

        Rows of one key from the same file (a fact reported twice in a filing
        with different values, ADR 7) are told apart by their data columns, in
        table order, so the same rows always keep the same one. Map columns cannot
        be ordered and are skipped.
        """
        order = [sf.col("ingest_run_id"), sf.col("source_file_path")]
        if not self.insert_only:
            order = [c.desc() for c in order]
        tiebreak = [
            sf.col(f.name).asc_nulls_last()
            for f in rows.schema.fields
            if f.name in self.data_columns(columns=rows.columns)
            and not isinstance(f.dataType, MapType)
        ]
        window = Window.partitionBy(*self.key).orderBy(*order, *tiebreak)
        return (
            rows.withColumn("_rank", sf.row_number().over(window))
            .where(sf.col("_rank") == 1)
            .drop("_rank")
        )

    def merge_statement(
        self, *, full_name: str, source: str, columns: Sequence[str]
    ) -> str:
        """Insert new keys. Unless the table is insert only, also update a row
        when the source file is newer than the one the row came from and the data
        differs. Either way, replaying a file, or loading an unchanged newer copy,
        changes nothing.

        `columns` are the target table's columns, in order.
        """
        written = self.written_columns(columns=columns)
        on = " AND ".join(f"t.`{c}` = s.`{c}`" for c in self.key)
        inserted = ", ".join(f"`{c}`" for c in written)
        values = ", ".join(f"s.`{c}`" for c in written)
        update = ""
        if not self.insert_only:
            unchanged = " AND ".join(
                f"t.`{c}` <=> s.`{c}`" for c in self.data_columns(columns=columns)
            )
            updates = ", ".join(
                f"`{c}` = s.`{c}`" for c in written if c not in self.key
            )
            update = (
                f"WHEN MATCHED AND s.ingest_run_id > t.ingest_run_id"
                f" AND NOT ({unchanged})\n  THEN UPDATE SET {updates}\n"
            )
        return (
            f"MERGE INTO {full_name} AS t\nUSING {source} AS s\nON {on}\n"
            f"{update}"
            f"WHEN NOT MATCHED\n  THEN INSERT ({inserted}) VALUES ({values})"
        )


FILINGS = SilverTable(
    name="filings",
    key=("pipeline_version", "entity_id", "accession_number"),
    derived=("amends_accession",),
)
ENTITIES = SilverTable(name="entities", key=("pipeline_version", "entity_id"))
FACTS = SilverTable(
    name="facts", key=("pipeline_version", "fact_key"), insert_only=True
)
# The ECB reference rates (ADR 15). A newer file's rate replaces an older one.
EXCHANGE_RATES = SilverTable(
    name="exchange_rates", key=("pipeline_version", "currency", "rate_date")
)

# Rebuilt in full by the metrics task (ADR 8): no merge keys.
METRIC_MAPPING = TableDefinition(package="xbrl_lakehouse.silver", name="metric_mapping")
METRIC_VALUES = TableDefinition(package="xbrl_lakehouse.silver", name="metric_values")
FACTS_QUARANTINE = TableDefinition(
    package="xbrl_lakehouse.silver", name="facts_quarantine"
)
