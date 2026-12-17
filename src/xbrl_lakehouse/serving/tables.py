import re
from importlib import resources


class ServingTable:
    """A Postgres copy of a Gold table, defined by sql/<name>.sql: the columns the
    API reads, named, typed and described as in Gold's contract (ADR 19), which
    tests/unit/serving/test_tables.py checks. It names no schema: the sync creates it
    in a new one."""

    COLUMN_LINE = re.compile(r"^    ([a-z]\w*) ([a-z]+(?:\(\d+,\d+\))?)", re.MULTILINE)

    def __init__(self, *, name: str) -> None:
        self.name = name

    @property
    def ddl(self) -> str:
        return ServingSql.read(name=self.name)

    @property
    def columns(self) -> dict[str, str]:
        """Each column's type, in DDL order."""
        body = self.ddl.partition("\n);")[0]
        return dict(self.COLUMN_LINE.findall(body))


class ServingSql:
    """What the sync creates in Postgres."""

    # A table comes after those its foreign keys point to.
    TABLES = tuple(
        ServingTable(name=name)
        for name in (
            "dim_company",
            "dim_metric",
            "dim_mapping",
            "fct_financials_history",
            "fct_financials",
            "fct_financials_original",
            "mart_company_comparison",
            "rpt_mapping_coverage",
        )
    )
    AS_OF_FUNCTION = "financials_as_of"

    @staticmethod
    def read(*, name: str) -> str:
        path = resources.files("xbrl_lakehouse.serving") / "sql" / f"{name}.sql"
        return path.read_text(encoding="utf-8")

    @classmethod
    def statements(cls) -> list[str]:
        """Everything to create in an empty schema, in order."""
        return [*(t.ddl for t in cls.TABLES), cls.read(name=cls.AS_OF_FUNCTION)]
