import logging
from functools import partial

from pyspark.sql import Column, DataFrame, SparkSession, Window, functions as sf

from xbrl_lakehouse.common.delta import DeltaHistory
from xbrl_lakehouse.common.keys import KeyHash
from xbrl_lakehouse.silver.protocols import SilverParser
from xbrl_lakehouse.silver.schemas import (
    COMPANYFACTS_JSON,
    FILING_ARRAYS,
    SUBMISSIONS_JSON,
    SilverConfig,
    SilverResult,
    SilverStream,
)
from xbrl_lakehouse.silver.tables import ENTITIES, FACTS, FILINGS, SilverTable

logger = logging.getLogger(__name__)


class BronzeParser:
    """What every parser of Bronze EDGAR rows shares. The parsers are pure
    DataFrame transforms, tested locally on the fixtures."""

    @staticmethod
    def text(*, column: Column) -> Column:
        """EDGAR writes "" for a missing value. Silver uses null."""
        return sf.nullif(sf.trim(column), sf.lit(""))

    @staticmethod
    def provenance(*, pipeline_version: int) -> list[Column]:
        """The provenance columns, from the Bronze row's own columns."""
        return [
            sf.col("file_path").alias("source_file_path"),
            sf.col("sha256").alias("file_sha256"),
            sf.col("ingest_run_id"),
            sf.lit(pipeline_version).cast("int").alias("pipeline_version"),
            sf.current_timestamp().alias("updated_at"),
        ]


class SubmissionsParser(BronzeParser):
    """Turns Bronze submissions rows into silver.filings and silver.entities rows.

    Each submissions file is a full snapshot of an entity, so the same filing
    arrives again with every new download. The merge keeps one row per key.
    """

    MAIN = "submissions"
    HISTORY = "submissions_history"
    FILING_INDEX_URL = "https://www.sec.gov/Archives/edgar/data/"
    # Annual and quarterly reports: the forms whose amendments are linked.
    PERIODIC_FORMS = ("10-K", "10-K405", "10-KT", "10-Q", "10-QT", "20-F", "40-F")

    @staticmethod
    def filings(*, bronze: DataFrame, pipeline_version: int) -> DataFrame:
        """One row per filing listed in a submissions or history file."""
        text = SubmissionsParser.text
        arrays = sf.when(
            sf.col("dataset") == SubmissionsParser.MAIN,
            sf.from_json("content", SUBMISSIONS_JSON)["filings"]["recent"],
        ).otherwise(sf.from_json("content", FILING_ARRAYS))
        # A missing array counts as empty, so arrays_zip pads its values with
        # nulls; one null array would make the whole zip null.
        no_values = sf.array().cast("array<string>")
        zipped = sf.arrays_zip(
            *(
                sf.coalesce(arrays[f.name], no_values).alias(f.name)
                for f in FILING_ARRAYS.fields
            )
        )
        exploded = bronze.where(
            sf.col("dataset").isin(SubmissionsParser.MAIN, SubmissionsParser.HISTORY)
        ).select("*", sf.explode(zipped).alias("f"))

        def field(*, name: str) -> Column:
            return sf.col("f")[name]

        form = text(column=field(name="form"))
        accession = text(column=field(name="accessionNumber"))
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
            sf.try_to_date(text(column=field(name="filingDate"))).alias("filing_date"),
            sf.try_to_timestamp(text(column=field(name="acceptanceDateTime"))).alias(
                "acceptance_at"
            ),
            sf.try_to_date(text(column=field(name="reportDate"))).alias("report_date"),
            text(column=field(name="act")).alias("act"),
            text(column=field(name="fileNumber")).alias("file_number"),
            text(column=field(name="items")).alias("items"),
            field(name="size").try_cast("bigint").alias("size_bytes"),
            sf.coalesce(field(name="isXBRL").try_cast("int") == 1, sf.lit(False)).alias(
                "is_xbrl"
            ),
            sf.coalesce(
                field(name="isInlineXBRL").try_cast("int") == 1, sf.lit(False)
            ).alias("is_inline_xbrl"),
            text(column=field(name="primaryDocument")).alias("primary_document"),
            text(column=field(name="primaryDocDescription")).alias(
                "primary_doc_description"
            ),
            filing_url.alias("filing_url"),
            *SubmissionsParser.provenance(pipeline_version=pipeline_version),
        )

    @staticmethod
    def entities(*, bronze: DataFrame, pipeline_version: int) -> DataFrame:
        """One row per main submissions file. History files hold no entity data."""
        text = SubmissionsParser.text
        doc = sf.from_json("content", SUBMISSIONS_JSON)
        business = doc["addresses"]["business"]
        foreign = sf.coalesce(business["isForeignLocation"], sf.lit(0)) == 1
        former_names = sf.transform(
            doc["formerNames"],
            lambda n: sf.struct(
                text(column=n["name"]).alias("name"),
                sf.try_to_date(sf.substring(n["from"], 1, 10)).alias("from_date"),
                sf.try_to_date(sf.substring(n["to"], 1, 10)).alias("to_date"),
            ),
        )
        return bronze.where(
            (sf.col("dataset") == SubmissionsParser.MAIN)
            & sf.col("entity_id").isNotNull()
        ).select(
            sf.col("entity_id"),
            text(column=doc["name"]).alias("name"),
            doc["tickers"].alias("tickers"),
            doc["exchanges"].alias("exchanges"),
            text(column=doc["fiscalYearEnd"]).alias("fiscal_year_end"),
            text(column=doc["entityType"]).alias("entity_type"),
            text(column=doc["sic"]).alias("sic"),
            text(column=doc["sicDescription"]).alias("sic_description"),
            text(column=sf.regexp_replace(doc["category"], "<br>", ", ")).alias(
                "filer_category"
            ),
            text(column=doc["stateOfIncorporation"]).alias("state_of_incorporation"),
            sf.coalesce(
                text(column=business["countryCode"]), sf.when(~foreign, sf.lit("US"))
            ).alias("country"),
            text(column=doc["lei"]).alias("lei"),
            former_names.alias("former_names"),
            *SubmissionsParser.provenance(pipeline_version=pipeline_version),
        )

    @staticmethod
    def amendment_links(*, filings: DataFrame) -> DataFrame:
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


class FactsParser(BronzeParser):
    """Turns Bronze Company Facts rows into silver.facts rows (ADR 7).

    A Company Facts file nests facts as taxonomy -> concept -> unit -> list. Each
    level is exploded in turn, carrying the levels above it, until every row is
    one reported value. Every new download lists every fact again; the
    insert-only merge keeps the first row of each key.
    """

    DATASET = "companyfacts"

    @staticmethod
    def fact_key(
        *,
        entity_id: Column,
        taxonomy: Column,
        concept: Column,
        unit: Column,
        period_start: Column,
        period_end: Column,
        accession_number: Column,
    ) -> Column:
        """SHA-256 of the parts that identify a reported value (ADR 7). An
        instant's missing start hashes as empty."""
        return KeyHash.sha256(
            entity_id,
            taxonomy,
            concept,
            unit,
            period_start,
            period_end,
            accession_number,
        )

    @staticmethod
    def facts(*, bronze: DataFrame, pipeline_version: int) -> DataFrame:
        """One row per fact in a Company Facts file."""
        text = FactsParser.text
        carried = ["file_path", "sha256", "ingest_run_id", "entity_id"]
        doc = sf.from_json("content", COMPANYFACTS_JSON)
        taxonomies = bronze.where(
            (sf.col("dataset") == FactsParser.DATASET) & sf.col("entity_id").isNotNull()
        ).select(*carried, sf.explode(doc["facts"]).alias("taxonomy", "concepts"))
        concepts = taxonomies.select(
            *carried,
            "taxonomy",
            sf.explode("concepts").alias("concept", "detail"),
        )
        units = concepts.select(
            *carried,
            "taxonomy",
            "concept",
            sf.col("detail.label").alias("concept_label"),
            sf.explode("detail.units").alias("unit", "unit_facts"),
        )
        facts = units.select(
            *carried,
            "taxonomy",
            "concept",
            "concept_label",
            "unit",
            sf.explode("unit_facts").alias("f"),
        )

        period_start = sf.try_to_date(text(column=sf.col("f.start")))
        period_end = sf.try_to_date(text(column=sf.col("f.end")))
        accession = text(column=sf.col("f.accn"))
        return facts.where(
            period_end.isNotNull()
            & accession.isNotNull()
            & sf.col("taxonomy").isNotNull()
            & sf.col("concept").isNotNull()
            & sf.col("unit").isNotNull()
        ).select(
            FactsParser.fact_key(
                entity_id=sf.col("entity_id"),
                taxonomy=sf.col("taxonomy"),
                concept=sf.col("concept"),
                unit=sf.col("unit"),
                period_start=period_start,
                period_end=period_end,
                accession_number=accession,
            ).alias("fact_key"),
            sf.col("entity_id"),
            sf.col("taxonomy"),
            sf.col("concept"),
            sf.col("unit"),
            period_start.alias("period_start"),
            period_end.alias("period_end"),
            accession.alias("accession_number"),
            # Null if it is not a number or does not fit (the unreadable_value
            # rule quarantines it); more than 10 decimals are rounded.
            sf.col("f.val").try_cast("decimal(38,10)").alias("value"),
            sf.when(period_start.isNull(), sf.lit("instant"))
            .otherwise(sf.lit("duration"))
            .alias("period_type"),
            text(column=sf.col("f.form")).alias("form_type"),
            sf.try_to_date(text(column=sf.col("f.filed"))).alias("filed_date"),
            sf.col("f.fy").try_cast("int").alias("fiscal_year"),
            text(column=sf.col("f.fp")).alias("fiscal_period"),
            text(column=sf.col("f.frame")).alias("frame"),
            text(column=sf.col("concept_label")).alias("concept_label"),
            *FactsParser.provenance(pipeline_version=pipeline_version),
        )


class SilverLoader:
    """Loads new Bronze rows into Silver, one stream at a time (ADR 6, ADR 7).

    A stream over a Bronze table, with its own checkpoint, hands each batch of
    new rows to `merge_batch`, which parses them into each of the stream's
    tables and merges them on the table keys. Replaying a batch changes nothing.
    After the submissions stream, amendment links are recomputed over the whole
    filings table, because an amendment and its original can arrive in different
    files and batches.
    """

    TABLES: dict[SilverStream, tuple[SilverTable, ...]] = {
        SilverStream.SUBMISSIONS: (FILINGS, ENTITIES),
        SilverStream.COMPANYFACTS: (FACTS,),
    }
    PARSERS: dict[str, SilverParser] = {
        FILINGS.name: SubmissionsParser.filings,
        ENTITIES.name: SubmissionsParser.entities,
        FACTS.name: FactsParser.facts,
    }

    def __init__(self, *, spark: SparkSession, config: SilverConfig) -> None:
        self._spark = spark
        self._config = config

    def load(self, *, stream: SilverStream) -> SilverResult:
        config = self._config
        tables = self.TABLES[stream]
        names = {table: config.table(table=table) for table in tables}
        for table, name in names.items():
            table.create(spark=self._spark, full_name=name)
        versions = {
            table: self.table_version(table=name) for table, name in names.items()
        }

        source = config.bronze_table(stream=stream)
        logger.info("%s: %s -> v%d", stream, source, config.pipeline_version)
        query = (
            self._spark.readStream.table(source)
            .writeStream.foreachBatch(
                partial(SilverLoader.merge_batch, config=config, stream=stream)
            )
            .option("checkpointLocation", config.checkpoint(stream=stream))
            .trigger(availableNow=True)
            .start()
        )
        query.awaitTermination()

        # Counted before the amendment links, which are merges too.
        result = SilverResult()
        for table, name in names.items():
            result.inserted[table.name], result.updated[table.name] = self.merged_rows(
                table=name, since=versions[table]
            )
        if stream is SilverStream.SUBMISSIONS:
            result.amendments_linked = self.link_amendments()
        for table, name in names.items():
            result.rows[table.name] = (
                self._spark.table(name)
                .where(sf.col("pipeline_version") == config.pipeline_version)
                .count()
            )
        return result

    def table_version(self, *, table: str) -> int:
        """The table's latest Delta version."""
        return DeltaHistory(spark=self._spark, table=table).latest_version()

    def merged_rows(self, *, table: str, since: int) -> tuple[int, int]:
        """Rows inserted and updated by the MERGEs after version `since`.

        Read from the table history: the stream's own progress counts are not
        reliable on serverless, and the merges run where their results cannot be
        returned.
        """
        totals = DeltaHistory(spark=self._spark, table=table).totals(
            since=since,
            operations={DeltaHistory.MERGE},
            metrics=("numTargetRowsInserted", "numTargetRowsUpdated"),
        )
        return totals["numTargetRowsInserted"], totals["numTargetRowsUpdated"]

    @staticmethod
    def merge_batch(
        batch: DataFrame,
        batch_id: int,
        /,
        *,
        config: SilverConfig,
        stream: SilverStream,
    ) -> None:
        """Merge one batch of Bronze rows into each of the stream's tables. Runs
        inside the stream, so it uses the batch's own session, and on serverless
        its logs do not reach the task output.

        batch and batch_id are positional only: foreachBatch passes them so."""
        spark = batch.sparkSession
        for table in SilverLoader.TABLES[stream]:
            rows = SilverLoader.PARSERS[table.name](
                bronze=batch, pipeline_version=config.pipeline_version
            )
            view = f"silver_{table.name}_batch"
            table.one_per_key(rows=rows).createOrReplaceTempView(view)
            target = config.table(table=table)
            columns = spark.table(target).columns
            spark.sql(
                table.merge_statement(full_name=target, source=view, columns=columns)
            )

    def link_amendments(self) -> int:
        """Set amends_accession where it changed. Returns the rows updated."""
        target = self._config.table(table=FILINGS)
        filings = self._spark.table(target).where(
            sf.col("pipeline_version") == self._config.pipeline_version
        )
        SubmissionsParser.amendment_links(filings=filings).createOrReplaceTempView(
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
