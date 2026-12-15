from typing import ClassVar

from pydantic import BaseModel, ConfigDict, Field
from pyspark.sql.types import (
    ArrayType,
    IntegerType,
    LongType,
    StringType,
    StructField,
    StructType,
)

from xbrl_lakehouse.silver.tables import SilverTable

# The filing list is columnar: one array per field, all the same length. It sits
# under filings.recent in a submissions file, and at the top of a history file.
FILING_ARRAYS = StructType(
    [
        StructField("accessionNumber", ArrayType(StringType())),
        StructField("filingDate", ArrayType(StringType())),
        StructField("reportDate", ArrayType(StringType())),
        StructField("acceptanceDateTime", ArrayType(StringType())),
        StructField("act", ArrayType(StringType())),
        StructField("form", ArrayType(StringType())),
        StructField("fileNumber", ArrayType(StringType())),
        StructField("items", ArrayType(StringType())),
        StructField("size", ArrayType(LongType())),
        StructField("isXBRL", ArrayType(IntegerType())),
        StructField("isInlineXBRL", ArrayType(IntegerType())),
        StructField("primaryDocument", ArrayType(StringType())),
        StructField("primaryDocDescription", ArrayType(StringType())),
    ]
)

_ADDRESS = StructType(
    [
        StructField("stateOrCountry", StringType()),
        StructField("isForeignLocation", IntegerType()),
        StructField("countryCode", StringType()),
    ]
)

SUBMISSIONS_JSON = StructType(
    [
        StructField("name", StringType()),
        StructField("tickers", ArrayType(StringType())),
        StructField("exchanges", ArrayType(StringType())),
        StructField("fiscalYearEnd", StringType()),
        StructField("entityType", StringType()),
        StructField("sic", StringType()),
        StructField("sicDescription", StringType()),
        StructField("category", StringType()),
        StructField("stateOfIncorporation", StringType()),
        StructField("lei", StringType()),
        StructField("addresses", StructType([StructField("business", _ADDRESS)])),
        StructField(
            "formerNames",
            ArrayType(
                StructType(
                    [
                        StructField("name", StringType()),
                        StructField("from", StringType()),
                        StructField("to", StringType()),
                    ]
                )
            ),
        ),
        StructField("filings", StructType([StructField("recent", FILING_ARRAYS)])),
    ]
)


class SilverConfig(BaseModel):
    """Where the Silver job reads and writes. The bundle passes the locations."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    # Bump when a change to the Silver logic should rebuild Silver from Bronze.
    # Rows of each version sit side by side, and each version has its own
    # checkpoints, so a new version reloads every Bronze row.
    PIPELINE_VERSION: ClassVar[int] = 1

    catalog: str = Field(min_length=1)
    bronze_schema: str = Field(min_length=1)
    silver_schema: str = Field(min_length=1)
    checkpoint_root: str = Field(pattern=r"^/Volumes/[^/]+/[^/]+/[^/]+")
    pipeline_version: int = PIPELINE_VERSION

    @property
    def bronze_submissions(self) -> str:
        return f"{self.catalog}.{self.bronze_schema}.edgar_submissions"

    def table(self, table: SilverTable) -> str:
        return f"{self.catalog}.{self.silver_schema}.{table.name}"

    def checkpoint(self, stream: str) -> str:
        root = self.checkpoint_root.rstrip("/")
        return f"{root}/silver/v{self.pipeline_version}/{stream}"


class SilverResult(BaseModel):
    """What one run changed, and the table sizes after it, by table name."""

    amendments_linked: int = 0
    inserted: dict[str, int] = Field(default_factory=dict)
    updated: dict[str, int] = Field(default_factory=dict)
    rows: dict[str, int] = Field(default_factory=dict)
