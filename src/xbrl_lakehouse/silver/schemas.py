import csv
from collections import Counter
from enum import StrEnum
from importlib import resources
from importlib.resources.abc import Traversable
from typing import Any, ClassVar, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pyspark.sql import DataFrame
from pyspark.sql.types import (
    ArrayType,
    IntegerType,
    MapType,
    StringType,
    StructField,
    StructType,
)

from xbrl_lakehouse.common.tables import TableDefinition

# The filing list is columnar: one array per field, all the same length. It sits
# under filings.recent in a submissions file, and at the top of a history file.
# Every array is read as text, numbers too (size, isXBRL, isInlineXBRL): one element
# of an unexpected type would make a typed array null, and with it every filing of
# the file. The parser casts each value on its own.
FILING_ARRAYS = StructType(
    [
        StructField(name, ArrayType(StringType()))
        for name in (
            "accessionNumber",
            "filingDate",
            "reportDate",
            "acceptanceDateTime",
            "act",
            "form",
            "fileNumber",
            "items",
            "size",
            "isXBRL",
            "isInlineXBRL",
            "primaryDocument",
            "primaryDocDescription",
        )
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


# A Company Facts file. Taxonomies, concepts and units are maps because their keys
# are data: hundreds of concept names that differ by company and change over time.
COMPANYFACTS_FACT = StructType(
    [
        StructField("start", StringType()),
        StructField("end", StringType()),
        # val and fy are read as text and cast by the parser, each value on its own:
        # a number that does not fit its type then nulls only itself, whatever
        # spark.sql.json.enablePartialResults says. val becomes an exact decimal,
        # never floating point, for money.
        StructField("val", StringType()),
        StructField("accn", StringType()),
        StructField("fy", StringType()),
        StructField("fp", StringType()),
        StructField("form", StringType()),
        StructField("filed", StringType()),
        StructField("frame", StringType()),
    ]
)

COMPANYFACTS_CONCEPT = StructType(
    [
        StructField("label", StringType()),
        StructField("units", MapType(StringType(), ArrayType(COMPANYFACTS_FACT))),
    ]
)

COMPANYFACTS_JSON = StructType(
    [
        StructField(
            "facts",
            MapType(StringType(), MapType(StringType(), COMPANYFACTS_CONCEPT)),
        ),
    ]
)


class SilverStream(StrEnum):
    """A Silver stream: the Bronze table it reads (bronze_table). Each runs as its
    own task of the pipeline job, with its own checkpoint."""

    SUBMISSIONS = "submissions"
    COMPANYFACTS = "companyfacts"
    FSDS = "fsds"
    # ESEF reports (ADR 13).
    ESEF = "esef"
    # ECB euro reference rates (ADR 15).
    ECB = "ecb"

    @property
    def bronze_table(self) -> str:
        """edgar_<value>, esef_xbrl_json for ESEF, or ecb_exr for ECB."""
        if self is SilverStream.ESEF:
            return "esef_xbrl_json"
        if self is SilverStream.ECB:
            return "ecb_exr"
        return f"edgar_{self.value}"


class SilverConfig(BaseModel):
    """Where the Silver job reads and writes. The bundle passes the locations."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    # Bump when a change to the Silver logic should rebuild Silver from Bronze.
    # Rows of each version sit side by side, and each version has its own
    # checkpoints, so a new version reloads every Bronze row. Bump the
    # pipeline_version var in dbt/dbt_project.yml with it, so Gold reads the new
    # rows (a unit test checks they are equal).
    PIPELINE_VERSION: ClassVar[int] = 1

    catalog: str = Field(min_length=1)
    bronze_schema: str = Field(min_length=1)
    silver_schema: str = Field(min_length=1)
    checkpoint_root: str = Field(pattern=r"^/Volumes/[^/]+/[^/]+/[^/]+")
    pipeline_version: int = PIPELINE_VERSION

    def bronze_table(self, *, stream: SilverStream) -> str:
        return f"{self.catalog}.{self.bronze_schema}.{stream.bronze_table}"

    @property
    def esef_index_table(self) -> str:
        """The ESEF index files, read with each batch of ESEF reports."""
        return f"{self.catalog}.{self.bronze_schema}.esef_index"

    def table(self, *, table: TableDefinition) -> str:
        return f"{self.catalog}.{self.silver_schema}.{table.name}"

    def checkpoint(self, *, stream: SilverStream) -> str:
        root = self.checkpoint_root.rstrip("/")
        return f"{root}/silver/v{self.pipeline_version}/{stream.value}"


class SilverResult(BaseModel):
    """What one run changed, and the table sizes after it, by table name."""

    amendments_linked: int = 0
    inserted: dict[str, int] = Field(default_factory=dict)
    updated: dict[str, int] = Field(default_factory=dict)
    rows: dict[str, int] = Field(default_factory=dict)


class CanonicalMetric(StrEnum):
    """The metrics every company is compared on (spec: Canonical metric mapping)."""

    REVENUE = "revenue"
    OPERATING_INCOME = "operating_income"
    NET_INCOME = "net_income"
    TOTAL_ASSETS = "total_assets"
    TOTAL_LIABILITIES = "total_liabilities"
    CASH = "cash"
    TOTAL_EQUITY = "total_equity"
    LIABILITIES_AND_EQUITY = "liabilities_and_equity"

    @property
    def period_type(self) -> "PeriodType":
        """Income statement metrics cover a period; balance sheet ones a date."""
        durations = {
            CanonicalMetric.REVENUE,
            CanonicalMetric.OPERATING_INCOME,
            CanonicalMetric.NET_INCOME,
        }
        return PeriodType.DURATION if self in durations else PeriodType.INSTANT


class PeriodType(StrEnum):
    INSTANT = "instant"
    DURATION = "duration"


class MappingConfidence(StrEnum):
    """high: the definition matches. medium: close, with a known difference.
    low: an extension concept or a judgement."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class NullReason(StrEnum):
    """Why a metric value is null. Never zero instead."""

    NOT_REPORTED = "not_reported"
    CONFLICT = "conflict"


class MetricMappingRow(BaseModel):
    """One concept-to-metric row of the mapping CSV (ADR 8)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    mapping_id: str = Field(
        pattern=r"^[a-z_]+:[a-z-]+:\w+(:(\d{10}|[A-Z0-9]{18}\d{2})(:\w+=\w+(;\w+=\w+)*)?)?$"
    )
    taxonomy: Literal["us-gaap", "ifrs-full", "ext"]
    concept: str = Field(pattern=r"^\w+$")
    # Empty for a fact without dimensions; Axis=Member pairs as silver.facts
    # states them for one dimensional fact (ADR 12).
    dimensions: str | None = Field(default=None, pattern=r"^\w+=\w+(;\w+=\w+)*$")
    canonical_metric: CanonicalMetric
    # Empty for every entity; a CIK or an LEI for a company-specific row.
    entity_scope: str | None = Field(
        default=None, pattern=r"^(\d{10}|[A-Z0-9]{18}\d{2})$"
    )
    period_type: PeriodType
    unit_type: Literal["monetary"]
    sign_multiplier: Literal[1, -1]
    priority: int = Field(ge=1)
    mapping_confidence: MappingConfidence
    mapping_rationale: str = Field(min_length=10)
    valid_from_year: int | None = None
    valid_to_year: int | None = None
    mapping_version: int = Field(ge=1)

    @field_validator(
        "dimensions", "entity_scope", "valid_from_year", "valid_to_year", mode="before"
    )
    @classmethod
    def empty_is_none(cls, value: Any) -> Any:
        """An empty CSV cell means no value."""
        return None if value == "" else value

    @field_validator("sign_multiplier", mode="before")
    @classmethod
    def integer(cls, value: Any) -> Any:
        """CSV cells are text; the literal check needs the number."""
        return int(value) if isinstance(value, str) else value

    @model_validator(mode="after")
    def consistent(self) -> Self:
        expected_id = f"{self.canonical_metric}:{self.taxonomy}:{self.concept}"
        if self.entity_scope:
            expected_id += f":{self.entity_scope}"
        if self.dimensions:
            expected_id += f":{self.dimensions}"
        if self.mapping_id != expected_id:
            raise ValueError(f"mapping_id should be {expected_id}")
        if self.period_type != self.canonical_metric.period_type:
            raise ValueError(f"{self.canonical_metric} is a {self.period_type} metric")
        if self.taxonomy == "ext" and not self.entity_scope:
            raise ValueError("an extension concept is mapped for one entity only")
        if self.dimensions and (
            not self.entity_scope or self.mapping_confidence != "low"
        ):
            raise ValueError("a dimension member is mapped for one entity, at low")
        if (
            self.valid_from_year
            and self.valid_to_year
            and self.valid_from_year > self.valid_to_year
        ):
            raise ValueError("valid_from_year is after valid_to_year")
        return self


class MetricMapping(BaseModel):
    """The mapping CSV shipped in the package: silver/mapping/metric_mapping.csv.
    Every row carries the same mapping_version, increased on any change."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    FILE: ClassVar[str] = "metric_mapping.csv"

    rows: tuple[MetricMappingRow, ...] = Field(min_length=1)

    @classmethod
    def path(cls) -> Traversable:
        return resources.files("xbrl_lakehouse.silver") / "mapping" / cls.FILE

    @classmethod
    def load(cls) -> "MetricMapping":
        lines = cls.path().read_text(encoding="utf-8").splitlines()
        return cls.model_validate({"rows": list(csv.DictReader(lines))})

    @property
    def version(self) -> int:
        return self.rows[0].mapping_version

    @model_validator(mode="after")
    def consistent(self) -> Self:
        versions = {row.mapping_version for row in self.rows}
        if len(versions) != 1:
            raise ValueError(f"rows of more than one mapping version: {versions}")
        duplicates = [
            key
            for key, count in Counter(row.mapping_id for row in self.rows).items()
            if count > 1
        ]
        # Two rows at one priority would make every filing that reports both a
        # conflict; the order between concepts is decided here, once.
        same_priority = [
            key
            for key, count in Counter(
                (row.canonical_metric, row.entity_scope, row.priority)
                for row in self.rows
            ).items()
            if count > 1
        ]
        if duplicates or same_priority:
            raise ValueError(
                f"duplicate mapping_id {duplicates} or priority {same_priority}"
            )
        return self


class MetricsConfig(BaseModel):
    """Where the metrics task reads and writes. The bundle passes the locations."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    catalog: str = Field(min_length=1)
    silver_schema: str = Field(min_length=1)
    ops_schema: str = Field(min_length=1)
    run_id: str = Field(min_length=1)
    pipeline_version: int = SilverConfig.PIPELINE_VERSION

    def table(self, *, table: TableDefinition) -> str:
        return f"{self.catalog}.{self.silver_schema}.{table.name}"

    def ops_table(self, *, table: TableDefinition) -> str:
        return f"{self.catalog}.{self.ops_schema}.{table.name}"


class MetricsResult(BaseModel):
    """What one metrics run wrote."""

    mapping_version: int
    mapping_rows: int
    values: int = 0
    derived: int = 0
    nulls: dict[str, int] = Field(default_factory=dict)
    quarantined: int = 0


class MetricResolution(BaseModel):
    """The DataFrames one resolution produces, before they are written."""

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    candidates: DataFrame
    values: DataFrame
    quarantine: DataFrame
    expected: DataFrame
    # Original annual reports with annual facts, and whether they cover their
    # own fiscal year end (MetricResolver.annual_reports).
    reports: DataFrame
