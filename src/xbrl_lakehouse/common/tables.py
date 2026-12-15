import re
from importlib import resources

from pyspark.sql import SparkSession


class TableDefinition:
    """A table defined by a DDL file, <package>/sql/<name>.sql.

    The file is a CREATE TABLE IF NOT EXISTS statement with a {table} placeholder
    and a comment on every column. It is the one definition of the table's
    columns. The file lives in the package of the code that writes the table.
    """

    NAME_PATTERN = re.compile(r"\w+(\.\w+){0,2}", re.ASCII)

    def __init__(self, package: str, name: str) -> None:
        self.package = package
        self.name = name

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.name!r})"

    @property
    def ddl(self) -> str:
        """The CREATE TABLE IF NOT EXISTS statement, with a {table} placeholder."""
        path = resources.files(self.package) / "sql" / f"{self.name}.sql"
        return path.read_text(encoding="utf-8")

    def create(self, spark: SparkSession, full_name: str) -> None:
        """Create the table unless it exists. An existing table is left as it is."""
        # A placeholder rather than IDENTIFIER(:table): open-source Spark 4.2
        # rejects parameter markers inside IDENTIFIER().
        spark.sql(self.ddl.replace("{table}", self.quote_name(full_name)))

    @classmethod
    def quote_name(cls, full_name: str) -> str:
        """catalog.schema.table with each part in backticks. Only letters, digits
        and underscores are accepted, so the name cannot change the statement."""
        if not cls.NAME_PATTERN.fullmatch(full_name):
            raise ValueError(f"not a plain table name: {full_name!r}")
        return ".".join(f"`{part}`" for part in full_name.split("."))
