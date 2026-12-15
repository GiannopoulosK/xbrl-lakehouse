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
