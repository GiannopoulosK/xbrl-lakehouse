import re
from pathlib import Path

import pytest

from xbrl_lakehouse.common.tables import TableDefinition


def test_table_names_are_quoted_and_checked() -> None:
    assert (
        TableDefinition.quote_name("cat.silver.filings") == "`cat`.`silver`.`filings`"
    )
    assert TableDefinition.quote_name("filings") == "`filings`"
    for name in ("cat.silver.filings; DROP TABLE x", "a.b.c.d", "a.`b`", ""):
        with pytest.raises(ValueError, match="not a plain table name"):
            TableDefinition.quote_name(name)


def test_ddl_is_read_from_the_package_sql_folder() -> None:
    table = TableDefinition("xbrl_lakehouse.silver", "filings")

    assert table.ddl.count("CREATE TABLE IF NOT EXISTS {table} (") == 1
    assert repr(table) == "TableDefinition('filings')"


DDL_FILES = sorted(
    (Path(__file__).resolve().parents[3] / "src" / "xbrl_lakehouse").glob("*/sql/*.sql")
)


@pytest.mark.parametrize(
    "path", DDL_FILES, ids=lambda p: f"{p.parent.parent.name}/{p.name}"
)
def test_every_ddl_file_comments_every_column(path: Path) -> None:
    table = TableDefinition(f"xbrl_lakehouse.{path.parent.parent.name}", path.stem)
    columns = [
        line
        for line in table.ddl.splitlines()
        if re.match(r"\s+\w+\s+[A-Z]", line) and not line.strip().startswith("--")
    ]

    assert table.ddl.count("CREATE TABLE IF NOT EXISTS {table} (") == 1
    assert "USING DELTA" in table.ddl
    assert columns
    assert all(" COMMENT '" in line for line in columns)
