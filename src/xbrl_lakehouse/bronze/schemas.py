from pydantic import BaseModel, ConfigDict, Field
from pyspark.sql.types import (
    LongType,
    StringType,
    StructField,
    StructType,
    TimestampType,
)

# The JSON Lines records the downloader writes (ingest.schemas.ManifestRecord).
# Read with this schema rather than inferred, so a new or misspelled field lands in
# the rescue column instead of changing the table.
MANIFEST_SCHEMA = StructType(
    [
        StructField("ingest_run_id", StringType()),
        StructField("source", StringType()),
        StructField("dataset", StringType()),
        StructField("entity_id", StringType()),
        StructField("source_url", StringType()),
        StructField("path", StringType()),
        StructField("sha256", StringType()),
        StructField("size_bytes", LongType()),
        StructField("last_modified", StringType()),
        StructField("fetched_at", TimestampType()),
        StructField("status", StringType()),
        StructField("error", StringType()),
    ]
)


class BronzeStream(BaseModel):
    """One Auto Loader stream: files matching a glob under the landing root, into
    one table."""

    model_config = ConfigDict(frozen=True)

    name: str
    glob: str
    table: str


class BronzeConfig(BaseModel):
    """Where the Bronze job reads from and writes to. The bundle passes these, so
    each target writes to its own schemas but reads the shared landing volume."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    catalog: str = Field(min_length=1)
    bronze_schema: str = Field(min_length=1)
    ops_schema: str = Field(min_length=1)
    landing_root: str = Field(pattern=r"^/Volumes/[^/]+/[^/]+/[^/]+")
    checkpoint_root: str = Field(pattern=r"^/Volumes/[^/]+/[^/]+/[^/]+")

    def table(self, schema: str, name: str) -> str:
        return f"{self.catalog}.{schema}.{name}"

    def source(self, glob: str) -> str:
        return f"{self.landing_root.rstrip('/')}/{glob}"

    def checkpoint(self, stream: BronzeStream) -> str:
        return f"{self.checkpoint_root.rstrip('/')}/bronze/{stream.name}"

    @property
    def companyfacts(self) -> BronzeStream:
        return BronzeStream(
            name="edgar_companyfacts",
            glob="edgar/*/*/companyfacts_*.json",
            table=self.table(self.bronze_schema, "edgar_companyfacts"),
        )

    @property
    def submissions(self) -> BronzeStream:
        # Matches submissions_ and submissions_history_ files: one table, told
        # apart by the dataset column.
        return BronzeStream(
            name="edgar_submissions",
            glob="edgar/*/*/submissions_*.json",
            table=self.table(self.bronze_schema, "edgar_submissions"),
        )

    @property
    def manifest(self) -> BronzeStream:
        return BronzeStream(
            name="ingest_manifest",
            glob="manifests/*/*.jsonl",
            table=self.table(self.ops_schema, "ingest_manifest"),
        )


class BronzeResult(BaseModel):
    """Rows each stream appended in one run, by stream name."""

    rows: dict[str, int] = Field(default_factory=dict)
