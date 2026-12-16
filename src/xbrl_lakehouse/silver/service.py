import logging
from functools import partial

from pyspark.sql import DataFrame, SparkSession, functions as sf

from xbrl_lakehouse.common.delta import DeltaHistory
from xbrl_lakehouse.silver.parsers import (
    EsefParser,
    ExchangeRatesParser,
    FactsParser,
    FinancialStatementsParser,
    SubmissionsParser,
)
from xbrl_lakehouse.silver.protocols import SilverParser
from xbrl_lakehouse.silver.schemas import (
    SilverConfig,
    SilverResult,
    SilverStream,
)
from xbrl_lakehouse.silver.tables import (
    ENTITIES,
    EXCHANGE_RATES,
    FACTS,
    FILINGS,
    SilverTable,
)

logger = logging.getLogger(__name__)


class SilverLoader:
    """Loads new Bronze rows into Silver, one stream at a time (ADR 6, ADR 7).

    A stream over a Bronze table, with its own checkpoint, hands each batch of
    new rows to `merge_batch`, which parses them into each of the stream's
    tables and merges them on the table keys. Replaying a batch changes nothing.
    After the submissions stream, amendment links are recomputed over the whole
    filings table, because an amendment and its original can arrive in different
    files and batches.

    Three streams write silver.facts: Company Facts, the data sets for what
    Company Facts leaves out (ADR 12), and ESEF reports (ADR 13), which also
    write filings and entities. The ECB stream writes the exchange rates
    (ADR 15).
    """

    PARSERS: dict[SilverStream, dict[SilverTable, SilverParser]] = {
        SilverStream.SUBMISSIONS: {
            FILINGS: SubmissionsParser.filings,
            ENTITIES: SubmissionsParser.entities,
        },
        SilverStream.COMPANYFACTS: {FACTS: FactsParser.facts},
        SilverStream.FSDS: {FACTS: FinancialStatementsParser.facts},
        SilverStream.ESEF: {
            FILINGS: EsefParser.filings,
            ENTITIES: EsefParser.entities,
            FACTS: EsefParser.facts,
        },
        SilverStream.ECB: {EXCHANGE_RATES: ExchangeRatesParser.rates},
    }

    def __init__(self, *, spark: SparkSession, config: SilverConfig) -> None:
        self._spark = spark
        self._config = config

    def load(self, *, stream: SilverStream) -> SilverResult:
        config = self._config
        tables = self.PARSERS[stream]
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

        A data sets batch is widened to whole quarter files, read from the Bronze
        table: a file's num.txt lines need its sub.txt lines, and a batch may
        hold only part of a file. An ESEF batch is widened with each report's
        entry in the Bronze index files.

        batch and batch_id are positional only: foreachBatch passes them so."""
        spark = batch.sparkSession
        if stream is SilverStream.FSDS:
            files = batch.select("file_path").distinct()
            batch = spark.table(config.bronze_table(stream=stream)).join(
                files, "file_path"
            )
        if stream is SilverStream.ESEF:
            batch = EsefParser.with_index(
                reports=batch, index=spark.table(config.esef_index_table)
            )
        for table, parser in SilverLoader.PARSERS[stream].items():
            rows = parser(bronze=batch, pipeline_version=config.pipeline_version)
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
