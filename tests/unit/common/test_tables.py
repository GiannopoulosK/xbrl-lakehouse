import re
from pathlib import Path

import pytest

from xbrl_lakehouse.common.tables import TableDefinition


def test_table_names_are_quoted_and_checked() -> None:
    assert (
        TableDefinition.quote_name(full_name="cat.silver.filings")
        == "`cat`.`silver`.`filings`"
    )
    assert TableDefinition.quote_name(full_name="filings") == "`filings`"
    for name in ("cat.silver.filings; DROP TABLE x", "a.b.c.d", "a.`b`", ""):
        with pytest.raises(ValueError, match="not a plain table name"):
            TableDefinition.quote_name(full_name=name)


def test_ddl_is_read_from_the_package_sql_folder() -> None:
    table = TableDefinition(package="xbrl_lakehouse.silver", name="filings")

    assert table.ddl.count("CREATE TABLE IF NOT EXISTS {table} (") == 1
    assert repr(table) == "TableDefinition('filings')"


# The Delta tables. serving/ creates Postgres ones: tests/unit/serving/test_tables.py.
DDL_FILES = sorted(
    path
    for path in (Path(__file__).resolve().parents[3] / "src" / "xbrl_lakehouse").glob(
        "*/sql/*.sql"
    )
    if path.parent.parent.name != "serving"
)


@pytest.mark.parametrize(
    "path", DDL_FILES, ids=lambda p: f"{p.parent.parent.name}/{p.name}"
)
def test_every_ddl_file_comments_every_column(path: Path) -> None:
    table = TableDefinition(
        package=f"xbrl_lakehouse.{path.parent.parent.name}", name=path.stem
    )
    column_lines = [
        line
        for line in table.ddl.splitlines()
        if re.match(r"\s+\w+\s+[A-Z]", line) and not line.strip().startswith("--")
    ]

    assert table.ddl.count("CREATE TABLE IF NOT EXISTS {table} (") == 1
    assert "USING DELTA" in table.ddl
    assert table.columns
    # Every column line is parsed, so create() can add a missing column.
    assert len(table.columns) == len(column_lines)
    assert all(" COMMENT '" in definition for _, definition in table.columns)
    assert not any(definition.endswith(",") for _, definition in table.columns)


class InlineTable(TableDefinition):
    def __init__(self, *, ddl: str) -> None:
        super().__init__(package="xbrl_lakehouse.common", name="inline")
        self._ddl = ddl

    @property
    def ddl(self) -> str:
        return self._ddl


def test_columns_are_read_in_order_without_trailing_commas() -> None:
    table = InlineTable(
        ddl="-- header\n"
        "CREATE TABLE IF NOT EXISTS {table} (\n"
        "  id     STRING NOT NULL COMMENT 'Key, with a comma, inside',\n"
        "  -- a note\n"
        "\n"
        "  value  DECIMAL(38,10) COMMENT 'The value'\n"
        ")\n"
        "USING DELTA\n"
    )

    assert table.columns == [
        ("id", "STRING NOT NULL COMMENT 'Key, with a comma, inside'"),
        ("value", "DECIMAL(38,10) COMMENT 'The value'"),
    ]


def test_a_line_that_is_not_a_column_is_refused() -> None:
    table = InlineTable(
        ddl="CREATE TABLE IF NOT EXISTS {table} (\nCONSTRAINT pk PRIMARY KEY (id)\n)\n"
    )

    with pytest.raises(ValueError, match="not a column line"):
        _ = table.columns
