import logging

from pyspark.sql import Column, DataFrame, SparkSession, functions as sf
from pyspark.sql.types import StructType

from xbrl_lakehouse.bronze.protocols import BronzeTransform
from xbrl_lakehouse.bronze.schemas import (
    BronzeConfig,
    BronzeResult,
    BronzeStream,
    FileKind,
)
from xbrl_lakehouse.bronze.spark_schemas import MANIFEST_SCHEMA
from xbrl_lakehouse.common.delta import DeltaHistory
from xbrl_lakehouse.common.landing import LandingLayout
from xbrl_lakehouse.common.schemas import EdgarDataset, Source

logger = logging.getLogger(__name__)


class BronzeLoader:
    """Loads landed files into Bronze tables, each file exactly once (ADR 5).

    The transforms are static and work on any DataFrame with the right columns, so
    they are tested locally on the fixtures. `load` wraps them in Auto Loader
    streams with an availableNow trigger, which only run on Databricks.

    Files are kept whole: one row per file, with its text and SHA-256. Parsing is
    Silver's job.
    """

    RESCUED_COLUMN = "_rescued_data"
    EDGAR_PATH_PATTERN = LandingLayout.file_pattern(
        source=Source.EDGAR, datasets=EdgarDataset
    )
    CIK_PATTERN = r"^CIK(\d{10})"

    def __init__(self, *, spark: SparkSession, config: BronzeConfig) -> None:
        self._spark = spark
        self._config = config

    def load(self) -> BronzeResult:
        result = BronzeResult()
        for stream in self._config.streams:
            result.rows[stream.name] = self._run(stream=stream)
        return result

    @staticmethod
    def landed_path(*, path: Column) -> Column:
        """A file URI as the volume path the downloader records: dbfs:/Volumes/x
        and file:///tmp/x become /Volumes/x and /tmp/x."""
        return sf.regexp_replace(path, r"^(?:dbfs|file):/*", "/")

    @staticmethod
    def edgar_files(*, raw: DataFrame) -> DataFrame:
        """Rows of a binaryFile read (path, modificationTime, length, content) as
        Bronze EDGAR rows.

        Parts of the path that do not match the landing layout are null, and so is
        the content of a file that is not valid UTF-8. Neither stops the load: the
        file is kept, with its hash, for the quality checks to report.
        """
        path = BronzeLoader.landed_path(path=sf.col("path"))

        def part(*, group: int) -> Column:
            return sf.nullif(
                sf.regexp_extract(path, BronzeLoader.EDGAR_PATH_PATTERN, group),
                sf.lit(""),
            )

        cik = sf.regexp_extract(
            part(group=LandingLayout.NAME_GROUP), BronzeLoader.CIK_PATTERN, 1
        )
        return raw.select(
            path.alias("file_path"),
            part(group=LandingLayout.DATASET_GROUP).alias("dataset"),
            sf.nullif(cik, sf.lit("")).alias("entity_id"),
            sf.try_to_date(part(group=LandingLayout.INGEST_DATE_GROUP)).alias(
                "ingest_date"
            ),
            part(group=LandingLayout.RUN_ID_GROUP).alias("ingest_run_id"),
            sf.col("length").alias("size_bytes"),
            sf.sha2(sf.col("content"), 256).alias("sha256"),
            sf.try_validate_utf8(sf.col("content").cast("string")).alias("content"),
            sf.col("modificationTime").alias("file_modified_at"),
            sf.current_timestamp().alias("loaded_at"),
        )

    @staticmethod
    def manifest(*, raw: DataFrame) -> DataFrame:
        """Rows of a JSON read with MANIFEST_SCHEMA as ops.ingest_manifest rows,
        with the manifest file each came from."""
        rescued = (
            sf.col(BronzeLoader.RESCUED_COLUMN)
            if BronzeLoader.RESCUED_COLUMN in raw.columns
            else sf.lit(None).cast("string")
        )
        return raw.select(
            *(sf.col(field.name) for field in MANIFEST_SCHEMA.fields),
            rescued.alias(BronzeLoader.RESCUED_COLUMN),
            BronzeLoader.landed_path(path=sf.col("_metadata.file_path")).alias(
                "manifest_path"
            ),
            sf.current_timestamp().alias("loaded_at"),
        )

    def _read(
        self, *, path: str, file_format: str, schema: StructType | None
    ) -> DataFrame:
        """An Auto Loader stream of the files matching path."""
        reader = (
            self._spark.readStream.format("cloudFiles")
            .option("cloudFiles.format", file_format)
            .option("cloudFiles.includeExistingFiles", "true")
        )
        if schema is not None:
            reader = reader.schema(schema).option(
                "rescuedDataColumn", self.RESCUED_COLUMN
            )
        return reader.load(path)

    # How each kind of file is read: Auto Loader format, transform, read schema.
    READERS: dict[FileKind, tuple[str, BronzeTransform, StructType | None]] = {
        FileKind.MANIFEST: ("json", manifest, MANIFEST_SCHEMA),
        FileKind.EDGAR_FILE: ("binaryFile", edgar_files, None),
    }

    def _run(self, *, stream: BronzeStream) -> int:
        """Create the stream's table from its DDL file if it is missing, append
        every file not yet loaded, then stop. Returns the rows appended, from the
        table history: the stream's own progress counts are not reliable on
        serverless (ADR 6)."""
        stream.definition.create(spark=self._spark, full_name=stream.table)
        history = DeltaHistory(spark=self._spark, table=stream.table)
        before = history.latest_version()
        source = self._config.source(glob=stream.glob)
        logger.info("%s: %s -> %s", stream.name, source, stream.table)
        file_format, transform, schema = self.READERS[stream.kind]
        query = (
            transform(
                raw=self._read(path=source, file_format=file_format, schema=schema)
            )
            .writeStream.option(
                "checkpointLocation", self._config.checkpoint(stream=stream)
            )
            .trigger(availableNow=True)
            .toTable(stream.table)
        )
        query.awaitTermination()
        rows = history.totals(
            since=before,
            operations={DeltaHistory.STREAMING_UPDATE},
            metrics=("numOutputRows",),
        )["numOutputRows"]
        logger.info("%s: %d new rows", stream.name, rows)
        return rows
