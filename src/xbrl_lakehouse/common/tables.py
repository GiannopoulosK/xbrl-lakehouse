import re
from importlib import resources

from pyspark.sql import SparkSession


class TableDefinition:
    """A table defined by a DDL file, <package>/sql/<name>.sql.

    The file is a CREATE TABLE IF NOT EXISTS statement with a {table} placeholder
    and a comment on every column, one column per line. It is the one definition
    of the table's columns. The file lives in the package of the code that writes
    the table.
    """

    NAME_PATTERN = re.compile(r"\w+(\.\w+){0,2}", re.ASCII)
    CREATE_LINE = "CREATE TABLE IF NOT EXISTS {table} ("
    # name, then the rest of the line without a trailing comma:
    #   status  STRING  COMMENT 'uploaded, unchanged or failed',
    COLUMN_LINE = re.compile(r"^\s+(?P<name>\w+)\s+(?P<definition>.+?),?\s*$")

    def __init__(self, *, package: str, name: str) -> None:
        self.package = package
        self.name = name

    def __repr__(self) -> str:
        return f"{type(self).__name__}({self.name!r})"

    @property
    def ddl(self) -> str:
        """The CREATE TABLE IF NOT EXISTS statement, with a {table} placeholder."""
        path = resources.files(self.package) / "sql" / f"{self.name}.sql"
        return path.read_text(encoding="utf-8")

    @property
    def columns(self) -> list[tuple[str, str]]:
        """(name, definition) of each column, in DDL order. The definition is the
        rest of the line: type, NOT NULL if any, and comment."""
        lines = self.ddl.splitlines()
        start = lines.index(self.CREATE_LINE) + 1
        columns: list[tuple[str, str]] = []
        for line in lines[start:]:
            if line.startswith(")"):
                break
            if not line.strip() or line.strip().startswith("--"):
                continue
            match = self.COLUMN_LINE.match(line)
            if match is None:
                raise ValueError(f"{self.name}.sql: not a column line: {line!r}")
            columns.append((match["name"], match["definition"]))
        return columns

    def create(self, *, spark: SparkSession, full_name: str) -> None:
        """Create the table unless it exists, then add any column of the DDL that
        an existing table lacks, at its DDL position (ADR 11).

        Columns are only ever added. A column added this way must be nullable,
        since existing rows have no value for it. A changed type, a removed or
        renamed column needs a new pipeline_version or a migration by hand.
        """
        table = self.quote_name(full_name=full_name)
        # A placeholder rather than IDENTIFIER(:table): open-source Spark 4.2
        # rejects parameter markers inside IDENTIFIER().
        spark.sql(self.ddl.replace("{table}", table))
        existing = {name.lower() for name in spark.table(table).columns}
        previous: str | None = None
        for name, definition in self.columns:
            if name.lower() not in existing:
                if "NOT NULL" in definition:
                    raise ValueError(
                        f"{full_name} lacks NOT NULL column {name}: existing rows "
                        "have no value for it, so it cannot be added"
                    )
                position = f"AFTER `{previous}`" if previous else "FIRST"
                spark.sql(
                    f"ALTER TABLE {table} ADD COLUMN `{name}` {definition} {position}"
                )
            previous = name

    @classmethod
    def quote_name(cls, *, full_name: str) -> str:
        """catalog.schema.table with each part in backticks. Only letters, digits
        and underscores are accepted, so the name cannot change the statement."""
        if not cls.NAME_PATTERN.fullmatch(full_name):
            raise ValueError(f"not a plain table name: {full_name!r}")
        return ".".join(f"`{part}`" for part in full_name.split("."))
