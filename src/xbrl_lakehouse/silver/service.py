import logging
from functools import partial

from pyspark.sql import Column, DataFrame, SparkSession, Window, functions as sf

from xbrl_lakehouse.silver.schemas import (
    FILING_ARRAYS,
    SUBMISSIONS_JSON,
    SilverConfig,
    SilverResult,
)
from xbrl_lakehouse.silver.tables import ENTITIES, FILINGS, SilverTable

logger = logging.getLogger(__name__)


class SubmissionsParser:
    """Turns Bronze submissions rows into silver.filings and silver.entities rows.

    Pure DataFrame transforms, tested locally on the fixtures. Each submissions
    file is a full snapshot of an entity, so the same filing arrives again with
    every new download: `latest` keeps one row per key, from the newest file.
    """

    MAIN = "submissions"
    HISTORY = "submissions_history"
    FILING_INDEX_URL = "https://www.sec.gov/Archives/edgar/data/"
    # Annual and quarterly reports: the forms whose amendments are linked.
    PERIODIC_FORMS = ("10-K", "10-K405", "10-KT", "10-Q", "10-QT", "20-F", "40-F")

    @staticmethod
    def text(column: Column) -> Column:
        """EDGAR writes "" for a missing value. Silver uses null."""
        return sf.nullif(sf.trim(column), sf.lit(""))

    @staticmethod
    def provenance(pipeline_version: int) -> list[Column]:
        return [
            sf.col("file_path").alias("source_file_path"),
            sf.col("sha256").alias("file_sha256"),
            sf.col("ingest_run_id"),
            sf.lit(pipeline_version).cast("int").alias("pipeline_version"),
            sf.current_timestamp().alias("updated_at"),
        ]

    @staticmethod
    def filings(bronze: DataFrame, pipeline_version: int) -> DataFrame:
        """One row per filing listed in a submissions or history file."""
        text = SubmissionsParser.text
        arrays = sf.when(
            sf.col("dataset") == SubmissionsParser.MAIN,
            sf.from_json("content", SUBMISSIONS_JSON)["filings"]["recent"],
        ).otherwise(sf.from_json("content", FILING_ARRAYS))
        zipped = sf.arrays_zip(
            *(arrays[f.name].alias(f.name) for f in FILING_ARRAYS.fields)
        )
        exploded = bronze.where(
            sf.col("dataset").isin(SubmissionsParser.MAIN, SubmissionsParser.HISTORY)
        ).select("*", sf.explode(zipped).alias("f"))

        def field(name: str) -> Column:
            return sf.col("f")[name]

        form = text(field("form"))
        accession = text(field("accessionNumber"))
        cik = sf.col("entity_id").cast("bigint").cast("string")
        filing_url = sf.concat(
            sf.lit(SubmissionsParser.FILING_INDEX_URL),
            cik,
            sf.lit("/"),
            sf.regexp_replace(accession, "-", ""),
            sf.lit("/"),
            accession,
            sf.lit("-index.htm"),
        )
        return exploded.where(
            accession.isNotNull() & sf.col("entity_id").isNotNull()
        ).select(
            sf.col("entity_id"),
            accession.alias("accession_number"),
            form.alias("form_type"),
            sf.regexp_replace(form, "/A$", "").alias("base_form"),
            sf.coalesce(form.endswith("/A"), sf.lit(False)).alias("is_amendment"),
            sf.try_to_date(text(field("filingDate"))).alias("filing_date"),
            sf.try_to_timestamp(text(field("acceptanceDateTime"))).alias(
                "acceptance_at"
            ),
            sf.try_to_date(text(field("reportDate"))).alias("report_date"),
            text(field("act")).alias("act"),
            text(field("fileNumber")).alias("file_number"),
            text(field("items")).alias("items"),
            field("size").alias("size_bytes"),
            sf.coalesce(field("isXBRL") == 1, sf.lit(False)).alias("is_xbrl"),
            sf.coalesce(field("isInlineXBRL") == 1, sf.lit(False)).alias(
                "is_inline_xbrl"
            ),
            text(field("primaryDocument")).alias("primary_document"),
            text(field("primaryDocDescription")).alias("primary_doc_description"),
            filing_url.alias("filing_url"),
            *SubmissionsParser.provenance(pipeline_version),
        )

    @staticmethod
    def entities(bronze: DataFrame, pipeline_version: int) -> DataFrame:
        """One row per main submissions file. History files hold no entity data."""
        text = SubmissionsParser.text
        doc = sf.from_json("content", SUBMISSIONS_JSON)
        business = doc["addresses"]["business"]
        foreign = sf.coalesce(business["isForeignLocation"], sf.lit(0)) == 1
        former_names = sf.transform(
            doc["formerNames"],
            lambda n: sf.struct(
                text(n["name"]).alias("name"),
                sf.try_to_date(sf.substring(n["from"], 1, 10)).alias("from_date"),
                sf.try_to_date(sf.substring(n["to"], 1, 10)).alias("to_date"),
            ),
        )
        return bronze.where(
            (sf.col("dataset") == SubmissionsParser.MAIN)
            & sf.col("entity_id").isNotNull()
        ).select(
            sf.col("entity_id"),
            text(doc["name"]).alias("name"),
            doc["tickers"].alias("tickers"),
            doc["exchanges"].alias("exchanges"),
            text(doc["fiscalYearEnd"]).alias("fiscal_year_end"),
            text(doc["entityType"]).alias("entity_type"),
            text(doc["sic"]).alias("sic"),
            text(doc["sicDescription"]).alias("sic_description"),
            text(sf.regexp_replace(doc["category"], "<br>", ", ")).alias(
                "filer_category"
            ),
            text(doc["stateOfIncorporation"]).alias("state_of_incorporation"),
            sf.coalesce(
                text(business["countryCode"]), sf.when(~foreign, sf.lit("US"))
            ).alias("country"),
            text(doc["lei"]).alias("lei"),
            former_names.alias("former_names"),
            *SubmissionsParser.provenance(pipeline_version),
        )

    @staticmethod
    def latest(rows: DataFrame, table: SilverTable) -> DataFrame:
        """One row per key: the one from the newest file. Run IDs start with
        their UTC start time, so they sort in run order."""
        newest_first = Window.partitionBy(*table.key).orderBy(
            sf.col("ingest_run_id").desc(), sf.col("source_file_path").desc()
        )
        return (
            rows.withColumn("_rank", sf.row_number().over(newest_first))
            .where(sf.col("_rank") == 1)
            .drop("_rank")
        )

    @staticmethod
    def amendment_links(filings: DataFrame) -> DataFrame:
        """amends_accession for every filing: for an amendment of a periodic
        report, the latest original with the same base form and report date filed
        on or before it; null for everything else, and for amendments with no such
        original.

        Only periodic reports qualify, because only for them does the report date
        identify what is amended. An insider can file several Form 4s on one day.
        """
        key = list(FILINGS.key)
        amendments = filings.where(
            sf.col("is_amendment")
            & sf.col("base_form").isin(*SubmissionsParser.PERIODIC_FORMS)
        ).alias("a")
        originals = filings.where(~sf.col("is_amendment")).alias("o")
        candidates = amendments.join(
            originals,
            (sf.col("a.pipeline_version") == sf.col("o.pipeline_version"))
            & (sf.col("a.entity_id") == sf.col("o.entity_id"))
            & (sf.col("o.form_type") == sf.col("a.base_form"))
            & (sf.col("o.report_date") == sf.col("a.report_date"))
            & (sf.col("o.filing_date") <= sf.col("a.filing_date")),
        ).select(
            *(sf.col(f"a.{c}").alias(c) for c in key),
            sf.col("o.accession_number").alias("amends_accession"),
            sf.col("o.filing_date").alias("_original_filed"),
        )
        newest_first = Window.partitionBy(*key).orderBy(
            sf.col("_original_filed").desc(), sf.col("amends_accession").desc()
        )
        links = (
            candidates.withColumn("_rank", sf.row_number().over(newest_first))
            .where(sf.col("_rank") == 1)
            .select(*key, "amends_accession")
        )
        return filings.select(*key).join(links, key, "left")


class SilverLoader:
    """Loads new Bronze submissions rows into silver.filings and silver.entities
    (ADR 6).

    A stream over the Bronze table, with its own checkpoint, hands each batch of
    new rows to `merge_batch`, which merges them on the table keys. Replaying a
    batch changes nothing. Amendment links are then recomputed over the whole
    filings table, because an amendment and its original can arrive in
    different files and batches.
    """

    def __init__(self, spark: SparkSession, config: SilverConfig) -> None:
        self._spark = spark
        self._config = config

    def load(self) -> SilverResult:
        config = self._config
        self.ensure_tables()
        versions = {
            config.table(t): self.table_version(config.table(t))
            for t in (FILINGS, ENTITIES)
        }
        source = config.bronze_submissions
        logger.info("submissions: %s -> v%d", source, config.pipeline_version)
        query = (
            self._spark.readStream.table(source)
            .writeStream.foreachBatch(partial(SilverLoader.merge_batch, config))
            .option("checkpointLocation", config.checkpoint("submissions"))
            .trigger(availableNow=True)
            .start()
        )
        query.awaitTermination()
        # Counted before the amendment links, which are merges too.
        result = SilverResult()
        for table in (FILINGS, ENTITIES):
            name = config.table(table)
            result.inserted[table.name], result.updated[table.name] = self.merged_rows(
                name, since=versions[name]
            )
        result.amendments_linked = self.link_amendments()
        for table in (FILINGS, ENTITIES):
            name = config.table(table)
            result.rows[table.name] = (
                self._spark.table(name)
                .where(sf.col("pipeline_version") == config.pipeline_version)
                .count()
            )
        return result

    def table_version(self, table: str) -> int:
        """The table's latest Delta version."""
        latest = self._spark.sql(f"DESCRIBE HISTORY {table} LIMIT 1").collect()
        return int(latest[0]["version"])

    def merged_rows(self, table: str, since: int) -> tuple[int, int]:
        """Rows inserted and updated by the MERGEs after version `since`.

        Read from the table history: the stream's own progress counts are not
        reliable on serverless, and the merges run where their results cannot be
        returned.
        """
        history = self._spark.sql(f"DESCRIBE HISTORY {table}").where(
            (sf.col("version") > since) & (sf.col("operation") == "MERGE")
        )
        inserted = updated = 0
        for row in history.select("operationMetrics").collect():
            metrics = row["operationMetrics"] or {}
            inserted += int(metrics.get("numTargetRowsInserted", 0))
            updated += int(metrics.get("numTargetRowsUpdated", 0))
        return inserted, updated

    def ensure_tables(self) -> None:
        for table in (FILINGS, ENTITIES):
            table.create(self._spark, self._config.table(table))

    @staticmethod
    def merge_batch(config: SilverConfig, batch: DataFrame, batch_id: int) -> None:
        """Merge one batch of Bronze rows. Runs inside the stream, so it uses the
        batch's own session, and on serverless its logs do not reach the task
        output."""
        spark = batch.sparkSession
        version = config.pipeline_version
        parsed = {
            FILINGS: SubmissionsParser.filings(batch, version),
            ENTITIES: SubmissionsParser.entities(batch, version),
        }
        for table, rows in parsed.items():
            view = f"silver_{table.name}_batch"
            SubmissionsParser.latest(rows, table).createOrReplaceTempView(view)
            target = config.table(table)
            columns = spark.table(target).columns
            spark.sql(table.merge_statement(target, view, columns))

    def link_amendments(self) -> int:
        """Set amends_accession where it changed. Returns the rows updated."""
        target = self._config.table(FILINGS)
        filings = self._spark.table(target).where(
            sf.col("pipeline_version") == self._config.pipeline_version
        )
        SubmissionsParser.amendment_links(filings).createOrReplaceTempView(
            "silver_amendment_links"
        )
        on = " AND ".join(f"t.`{c}` = s.`{c}`" for c in FILINGS.key)
        result = self._spark.sql(
            f"MERGE INTO {target} AS t USING silver_amendment_links AS s ON {on}\n"
            "WHEN MATCHED AND NOT (t.amends_accession <=> s.amends_accession)\n"
            "  THEN UPDATE SET amends_accession = s.amends_accession,"
            " updated_at = current_timestamp()"
        ).collect()
        return int(result[0]["num_updated_rows"]) if result else 0
