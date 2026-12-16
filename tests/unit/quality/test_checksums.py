from xbrl_lakehouse.quality.checksums import TableChecksums
from xbrl_lakehouse.quality.schemas import ChecksumSnapshot, TableChecksum


class FakeWarehouse:
    """Answers the information_schema query with fixed columns, and each
    checksum query with the row count and checksum of its table."""

    def __init__(self) -> None:
        self.statements: list[str] = []

    def execute_sql(
        self, *, warehouse_id: str, statement: str
    ) -> list[list[str | None]]:
        self.statements.append(statement)
        if "information_schema" in statement:
            return [
                ["dev_silver", "facts", "fact_key"],
                ["dev_silver", "facts", "value"],
                ["dev_silver", "facts", "updated_at"],
                ["dev_gold", "dim_company", "entity_id"],
            ]
        if "`facts`" in statement:
            return [["129466", "-5440683590402037611"]]
        return [["0", "0"]]


def test_a_snapshot_hashes_every_column_but_write_times() -> None:
    warehouse = FakeWarehouse()

    snapshot = TableChecksums(warehouse=warehouse, warehouse_id="wh").snapshot(
        catalog="xbrl_lakehouse", schemas=["dev_silver", "dev_gold"]
    )

    assert snapshot.tables == {
        "dev_silver.facts": TableChecksum(rows=129466, checksum="-5440683590402037611"),
        "dev_gold.dim_company": TableChecksum(rows=0, checksum="0"),
    }
    listing, facts, _ = warehouse.statements
    assert "table_schema in ('dev_silver', 'dev_gold')" in listing
    assert "`xbrl_lakehouse`.information_schema.columns" in listing
    assert "struct(`fact_key`, `value`)" in facts
    assert "from `xbrl_lakehouse`.`dev_silver`.`facts`" in facts


def test_differences_name_each_table_that_changed() -> None:
    same = TableChecksum(rows=5, checksum="1")
    before = ChecksumSnapshot(
        tables={"s.a": same, "s.b": same, "s.gone": same, "s.c": same}
    )
    after = ChecksumSnapshot(
        tables={
            "s.a": same,
            "s.b": TableChecksum(rows=6, checksum="2"),
            "s.c": TableChecksum(rows=5, checksum="3"),
            "s.new": same,
        }
    )

    assert before.differences(later=before) == []
    assert before.differences(later=after) == [
        "s.b: 5 rows -> 6 rows, checksum changed",
        "s.c: 5 rows -> 5 rows, checksum changed",
        "s.gone: gone",
        "s.new: new table",
    ]


def test_quoting() -> None:
    assert TableChecksums.identifier(name="we`ird") == "`we``ird`"
    assert TableChecksums.literal(value="it's") == "'it\\'s'"
