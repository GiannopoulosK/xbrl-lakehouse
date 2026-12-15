from typing import Protocol

from pyspark.sql import DataFrame


class BronzeTransform(Protocol):
    """Turns the rows of an Auto Loader read into the rows of a Bronze table."""

    def __call__(self, *, raw: DataFrame) -> DataFrame: ...
