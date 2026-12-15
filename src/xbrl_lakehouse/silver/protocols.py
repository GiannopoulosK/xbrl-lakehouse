from typing import Protocol

from pyspark.sql import DataFrame


class SilverParser(Protocol):
    """Parses a batch of Bronze rows into the rows of one Silver table."""

    def __call__(self, *, bronze: DataFrame, pipeline_version: int) -> DataFrame: ...
