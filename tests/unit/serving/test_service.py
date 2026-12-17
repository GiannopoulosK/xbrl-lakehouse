from collections.abc import Mapping, Sequence
from datetime import date

import pytest

from xbrl_lakehouse.integrations.postgres.schemas import TableLoad
from xbrl_lakehouse.serving.errors import EmptyGoldTableError
from xbrl_lakehouse.serving.service import GoldSync
from xbrl_lakehouse.serving.tables import ServingSql


class FakeGold:
    """One row in every table but the empty one: each column's own name."""

    def __init__(self, *, empty: str | None = None) -> None:
        self._empty = empty

    def query(
        self, *, statement: str, parameters: Mapping[str, str | int | date]
    ) -> list[dict[str, object]]:
        columns, table = statement.removeprefix("SELECT ").split(" FROM `c`.`g`.")
        # In another order than asked for.
        names = reversed(columns.split(", "))
        return [] if table == self._empty else [{name: name for name in names}]


class FakeDatabase:
    def __init__(self) -> None:
        self.loads: list[TableLoad] = []

    def replace_schema(
        self, *, schema: str, statements: Sequence[str], loads: Sequence[TableLoad]
    ) -> None:
        self.loads.extend(loads)


def test_copies_every_table_with_its_columns_in_order() -> None:
    database = FakeDatabase()

    rows = GoldSync(source=FakeGold(), source_schema="`c`.`g`", target=database).run()

    assert rows == {table.name: 1 for table in ServingSql.TABLES}
    for load in database.loads:
        assert load.rows == [tuple(load.columns)]


def test_an_empty_table_stops_the_sync_before_it_writes() -> None:
    database = FakeDatabase()
    gold = FakeGold(empty="rpt_mapping_coverage")

    with pytest.raises(EmptyGoldTableError, match="rpt_mapping_coverage"):
        GoldSync(source=gold, source_schema="`c`.`g`", target=database).run()
    assert database.loads == []
