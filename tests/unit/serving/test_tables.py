import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from xbrl_lakehouse.serving.tables import ServingSql, ServingTable

DBT = Path(__file__).resolve().parents[3] / "dbt"
POSTGRES_TYPES = {"string": "text", "int": "integer"}


def contract(*, table: str) -> dict[str, tuple[str, str]]:
    """The Postgres type and the description of each of the table's columns in Gold."""

    def load(*, path: str, kind: str) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = yaml.safe_load((DBT / path).read_text())[kind]
        return found

    models = [
        *load(path="models/gold/schema.yml", kind="models"),
        *load(path="seeds/schema.yml", kind="seeds"),
    ]
    model = next(m for m in models if m["name"] == table)
    seed_types = model.get("config", {}).get("column_types", {})
    columns = {}
    for column in model["columns"]:
        name = column["name"]
        kind = column.get("data_type") or seed_types[name]
        columns[name] = (
            POSTGRES_TYPES.get(kind, kind.replace("decimal", "numeric")),
            " ".join(column["description"].split()),
        )
    return columns


@pytest.mark.parametrize("table", ServingSql.TABLES, ids=lambda t: str(t.name))
def test_columns_match_golds_contract(table: ServingTable) -> None:
    comments = re.findall(
        rf"COMMENT ON COLUMN {table.name}\.(\w+) IS\s+'((?:[^']|'')*)';",
        table.ddl,
    )
    described = {name: text.replace("''", "'") for name, text in comments}
    gold = contract(table=table.name)

    assert table.columns
    for name, kind in table.columns.items():
        assert (kind, described.get(name)) == gold[name], name
    assert set(described) == set(table.columns)
