from collections.abc import Sequence

from pydantic import BaseModel


class TableLoad(BaseModel):
    """The rows to put into one table, each in the order of columns."""

    table: str
    columns: list[str]
    rows: Sequence[tuple[object, ...]]
