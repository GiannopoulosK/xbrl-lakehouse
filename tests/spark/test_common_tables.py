from pathlib import Path

import pytest
from pyspark.sql import SparkSession

from tests.spark.conftest import created_table
from xbrl_lakehouse.common.tables import TableDefinition

OLD = """CREATE TABLE IF NOT EXISTS {table} (
  id      STRING NOT NULL COMMENT 'Key',
  status  STRING COMMENT 'Status'
)
USING DELTA
"""


DDL_FILES = sorted(
    (Path(__file__).resolve().parents[2] / "src" / "xbrl_lakehouse").glob("*/sql/*.sql")
)


@pytest.mark.parametrize(
    "path", DDL_FILES, ids=lambda p: f"{p.parent.parent.name}/{p.name}"
)
def test_every_ddl_file_creates_its_columns_with_comments(
    spark: SparkSession, path: Path
) -> None:
    """Spark reads each DDL file as written: the parsed columns, in order, each
    with its comment (tests/unit/common/test_tables.py checks the text)."""
    table = TableDefinition(f"xbrl_lakehouse.{path.parent.parent.name}", path.stem)

    schema = created_table(spark, table)

    assert schema.fieldNames() == [name for name, _ in table.columns]
    assert all(f.metadata.get("comment") for f in schema.fields)


class InlineTable(TableDefinition):
    def __init__(self, ddl: str) -> None:
        super().__init__("xbrl_lakehouse.common", "inline")
        self._ddl = ddl

    @property
    def ddl(self) -> str:
        return self._ddl


@pytest.fixture
def name(spark: SparkSession) -> str:
    spark.sql("CREATE DATABASE IF NOT EXISTS ddl_evolution")
    spark.sql("DROP TABLE IF EXISTS spark_catalog.ddl_evolution.t")
    return "spark_catalog.ddl_evolution.t"


def test_create_adds_new_columns_at_their_ddl_position(
    spark: SparkSession, name: str
) -> None:
    InlineTable(OLD).create(spark, name)
    spark.sql(f"INSERT INTO {name} VALUES ('a', 'uploaded')")
    new = OLD.replace(
        "  status  STRING COMMENT 'Status'\n",
        "  error   STRING COMMENT 'Why it failed',\n"
        "  status  STRING COMMENT 'Status',\n"
        "  extra   BIGINT COMMENT 'Added last'\n",
    )

    InlineTable(new).create(spark, name)
    InlineTable(new).create(spark, name)  # a second run changes nothing

    fields = spark.table(name).schema.fields
    assert [(f.name, f.dataType.simpleString()) for f in fields] == [
        ("id", "string"),
        ("error", "string"),
        ("status", "string"),
        ("extra", "bigint"),
    ]
    assert fields[1].metadata["comment"] == "Why it failed"
    assert spark.table(name).collect()[0].asDict() == {
        "id": "a",
        "error": None,
        "status": "uploaded",
        "extra": None,
    }


def test_create_refuses_to_add_a_not_null_column(
    spark: SparkSession, name: str
) -> None:
    InlineTable(OLD).create(spark, name)
    new = OLD.replace(
        "  status  STRING COMMENT 'Status'\n",
        "  status  STRING COMMENT 'Status',\n  n  INT NOT NULL COMMENT 'N'\n",
    )

    with pytest.raises(ValueError, match="NOT NULL column n"):
        InlineTable(new).create(spark, name)
