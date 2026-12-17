from pyspark.sql import Column, DataFrame, Window, functions as sf

from xbrl_lakehouse.common.keys import KeyHash
from xbrl_lakehouse.silver.schemas import (
    COMPANYFACTS_JSON,
    FILING_ARRAYS,
    SUBMISSIONS_JSON,
)
from xbrl_lakehouse.silver.spark_schemas import ESEF_INDEX_JSON, XBRL_JSON
from xbrl_lakehouse.silver.tables import FILINGS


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
    FILED_DATE_SOURCE = "edgar_filing_date"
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
                sf.coalesce(sf.col("arrays")[f.name], no_values).alias(f.name)
                for f in FILING_ARRAYS.fields
            )
        )
        # Parsed once into a column, then zipped: inside the zip, each array
        # would parse the document again.
        keep = ("file_path", "sha256", "ingest_run_id", "entity_id")
        exploded = (
            bronze.where(
                sf.col("dataset").isin(
                    SubmissionsParser.MAIN, SubmissionsParser.HISTORY
                )
            )
            .select(*keep, arrays.alias("arrays"))
            .select(*keep, sf.explode(zipped).alias("f"))
        )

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
            sf.try_to_date(text(column=field(name="filingDate"))).alias("filed_date"),
            sf.lit(SubmissionsParser.FILED_DATE_SOURCE).alias("filed_date_source"),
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
            & (sf.col("o.filed_date") <= sf.col("a.filed_date")),
        ).select(
            *(sf.col(f"a.{c}").alias(c) for c in key),
            sf.col("o.accession_number").alias("amends_accession"),
            sf.col("o.filed_date").alias("_original_filed"),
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
            # Company Facts holds no facts with dimensions.
            sf.lit(None).cast("string").alias("dimensions"),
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


class FinancialStatementsParser(BronzeParser):
    """Turns bronze.edgar_fsds lines into silver.facts rows (ADR 12).

    Only what Company Facts leaves out: facts with dimensions, and facts of a
    concept the filer defined itself (a custom tag, whose version is the
    submission's accession number). Standard facts without dimensions are the
    Company Facts rows already, and co-registrant rows (coreg) are another
    entity's figures, so both are skipped.

    Each line is split by its file's header line, so a column is found by name.
    The data sets state a period as its end date and a number of quarters; the
    start is derived from them, exact for a fiscal year that ends on a month end.
    The parser needs every line of a quarter at once: the sub.txt lines give the
    entity, form and filing date of the num.txt lines.
    """

    CUSTOM_TAXONOMY = "ext"
    # The data sets mark a value with no dimension with an empty segments field,
    # and separate axis=member pairs with ";", ending with one.
    SEGMENT_END = ";$"

    @staticmethod
    def records(*, bronze: DataFrame, member: str) -> DataFrame:
        """A member's lines (line_number > 1), each as a map from its file's
        header names to the line's fields: `r`. The last column keeps any extra
        tab, as the footnote of a few num.txt lines has one. A line with fewer
        fields than its header is skipped."""
        lines = bronze.where(sf.col("member") == member)
        headers = lines.where(sf.col("line_number") == 1).select(
            "file_path", sf.split(sf.col("line"), "\t").alias("header")
        )
        body = lines.where(sf.col("line_number") > 1).join(headers, "file_path")
        fields = sf.split(sf.col("line"), "\t", sf.size(sf.col("header")))
        # Inside the when, not after a filter: Spark may build the map before it
        # filters, and a map of a short line fails the query.
        record = sf.when(
            sf.size(fields) == sf.size(sf.col("header")),
            sf.map_from_arrays(sf.col("header"), fields),
        )
        return body.select(
            "file_path", "sha256", "ingest_run_id", record.alias("r")
        ).where(sf.col("r").isNotNull())

    @staticmethod
    def field(*, name: str) -> Column:
        return BronzeParser.text(column=sf.col("r")[name])

    @staticmethod
    def facts(*, bronze: DataFrame, pipeline_version: int) -> DataFrame:
        """One silver.facts row per data sets value that Company Facts lacks."""
        parser = FinancialStatementsParser
        field = parser.field
        submissions = parser.records(bronze=bronze, member="sub.txt").select(
            "file_path",
            field(name="adsh").alias("adsh"),
            sf.lpad(field(name="cik"), 10, "0").alias("entity_id"),
            field(name="form").alias("form_type"),
            sf.try_to_date(field(name="filed"), format="yyyyMMdd").alias("filed_date"),
            field(name="fy").try_cast("int").alias("fiscal_year"),
            field(name="fp").alias("fiscal_period"),
        )
        labels = parser.records(bronze=bronze, member="tag.txt").select(
            "file_path",
            field(name="tag").alias("tag"),
            field(name="version").alias("version"),
            field(name="tlabel").alias("concept_label"),
        )
        values = parser.records(bronze=bronze, member="num.txt").select(
            "file_path",
            "sha256",
            "ingest_run_id",
            field(name="adsh").alias("adsh"),
            field(name="tag").alias("tag"),
            field(name="version").alias("version"),
            sf.try_to_date(field(name="ddate"), format="yyyyMMdd").alias("ddate"),
            field(name="qtrs").try_cast("int").alias("qtrs"),
            field(name="uom").alias("uom"),
            sf.nullif(
                sf.regexp_replace(
                    sf.coalesce(field(name="segments"), sf.lit("")),
                    parser.SEGMENT_END,
                    "",
                ),
                sf.lit(""),
            ).alias("dimensions"),
            field(name="coreg").alias("coreg"),
            # Null if it is not a number (the unreadable_value rule quarantines it).
            field(name="value").try_cast("decimal(38,10)").alias("value"),
        )
        custom = sf.col("version") == sf.col("adsh")
        kept = values.where(
            sf.col("coreg").isNull()
            & (sf.col("dimensions").isNotNull() | custom)
            & sf.col("ddate").isNotNull()
            & sf.col("qtrs").isNotNull()
            & sf.col("tag").isNotNull()
            & sf.col("uom").isNotNull()
        )
        facts = kept.join(submissions, ["file_path", "adsh"]).join(
            labels, ["file_path", "tag", "version"], "left"
        )

        taxonomy = sf.when(
            sf.col("version") == sf.col("adsh"), sf.lit(parser.CUSTOM_TAXONOMY)
        ).otherwise(sf.substring_index(sf.col("version"), "/", 1))
        period_start = sf.when(
            sf.col("qtrs") > 0,
            sf.date_add(sf.add_months(sf.col("ddate"), -3 * sf.col("qtrs")), 1),
        )
        key_parts = {
            "entity_id": sf.col("entity_id"),
            "taxonomy": taxonomy,
            "concept": sf.col("tag"),
            "unit": sf.col("uom"),
            "period_start": period_start,
            "period_end": sf.col("ddate"),
            "accession_number": sf.col("adsh"),
        }
        # A fact without dimensions hashes as Company Facts does (ADR 7); the
        # dimensions are added only where there are some.
        fact_key = sf.when(
            sf.col("dimensions").isNull(), FactsParser.fact_key(**key_parts)
        ).otherwise(KeyHash.sha256(*key_parts.values(), sf.col("dimensions")))
        return facts.select(
            fact_key.alias("fact_key"),
            sf.col("entity_id"),
            taxonomy.alias("taxonomy"),
            sf.col("tag").alias("concept"),
            sf.col("uom").alias("unit"),
            sf.col("dimensions"),
            period_start.alias("period_start"),
            sf.col("ddate").alias("period_end"),
            sf.col("adsh").alias("accession_number"),
            sf.col("value"),
            sf.when(sf.col("qtrs") == 0, sf.lit("instant"))
            .otherwise(sf.lit("duration"))
            .alias("period_type"),
            sf.col("form_type"),
            sf.col("filed_date"),
            sf.col("fiscal_year"),
            sf.col("fiscal_period"),
            sf.lit(None).cast("string").alias("frame"),
            sf.col("concept_label"),
            *parser.provenance(pipeline_version=pipeline_version),
        )


class EsefParser(BronzeParser):
    """Turns Bronze ESEF reports (xBRL-JSON, ADR 13) into silver.facts,
    silver.filings and silver.entities rows.

    A report row is first widened with its filing's entry in the index files
    (`with_index`): the publication date, the period end, the viewer URL and the
    entity's name are there, not in the report. The filing ID stands in for the
    accession number, and the LEI for the CIK.

    Facts: numeric facts only (those with a unit), of the report's own entity.
    xBRL-JSON states a period end as the exclusive midnight after it
    (2025-01-01T00:00:00/2026-01-01T00:00:00 is the year 2025), so a midnight
    end is moved back a day. A concept's taxonomy is told by its namespace:
    ifrs-full, esef_cor, or ext for one the filer defined. Prefixes are dropped
    from concepts, units (iso4217:EUR is EUR) and dimensions, which are written
    as the data sets do, Axis=Member pairs separated by ";", sorted by axis.
    """

    DATASET = "xbrl_json"
    INDEX_DATASET = "index"
    FORM_TYPE = "ESEF annual report"
    SITE = "https://filings.xbrl.org"
    CUSTOM_TAXONOMY = "ext"
    TAXONOMIES = (
        ("ifrs-full", r"^https?://xbrl\.ifrs\.org/taxonomy/[^/]+/ifrs-full$"),
        ("esef_cor", r"^https?://www\.esma\.europa\.eu/taxonomy/[^/]+/esef_cor$"),
    )
    REPORT_NAME = r"/xbrl_json_([^/]+)\.json$"
    INDEX_NAME = r"/index_([^/]+)\.json$"
    PREFIX = r"^[^:]*:"
    MIDNIGHT = r"T00:00:00(\.0+)?(Z|[+-]00:00)?$"
    PUBLISHED = "xbrl_filings_published"
    DATE_ADDED = "xbrl_filings_date_added"

    @staticmethod
    def with_index(*, reports: DataFrame, index: DataFrame) -> DataFrame:
        """Bronze report rows with `filing_id` (from the file name) and `filing`:
        its entry in the latest copy of each index file, with `entity_name`.
        Null when no index file lists it."""
        parser = EsefParser
        reports = reports.withColumn(
            "filing_id",
            sf.nullif(
                sf.regexp_extract("file_path", parser.REPORT_NAME, 1), sf.lit("")
            ),
        )
        newest = Window.partitionBy("index_name").orderBy(
            sf.col("ingest_run_id").desc(), sf.col("file_path").desc()
        )
        files = (
            index.where(
                (sf.col("dataset") == parser.INDEX_DATASET)
                & sf.col("content").isNotNull()
            )
            .withColumn(
                "index_name", sf.regexp_extract("file_path", parser.INDEX_NAME, 1)
            )
            .withColumn("_rank", sf.row_number().over(newest))
            .where(sf.col("_rank") == 1)
            .select(
                "index_name",
                sf.col("ingest_run_id").alias("index_run_id"),
                sf.from_json("content", ESEF_INDEX_JSON).alias("doc"),
            )
        )
        filings = files.select(
            "index_name", "index_run_id", sf.explode("doc.data").alias("f")
        ).join(
            reports.select(sf.col("filing_id").alias("fxo_id")).distinct(),
            sf.col("f.attributes.fxo_id") == sf.col("fxo_id"),
            "left_semi",
        )
        entities = files.select(
            sf.col("index_name").alias("entity_index"),
            sf.explode("doc.included").alias("e"),
        )
        entries = filings.join(
            entities,
            (sf.col("index_name") == sf.col("entity_index"))
            & (sf.col("f.relationships.entity.data.id") == sf.col("e.id")),
            "left",
        ).select(
            sf.col("f.attributes.fxo_id").alias("filing_id"),
            "index_run_id",
            sf.struct(
                sf.col("f.attributes.*"),
                sf.col("e.attributes.name").alias("entity_name"),
            ).alias("filing"),
        )
        # A filing listed by more than one index file: the newest entry.
        one = Window.partitionBy("filing_id").orderBy(sf.col("index_run_id").desc())
        latest = (
            entries.withColumn("_rank", sf.row_number().over(one))
            .where(sf.col("_rank") == 1)
            .drop("_rank", "index_run_id")
        )
        return reports.join(latest, "filing_id", "left")

    @staticmethod
    def inclusive_end(*, period: Column) -> Column:
        """The last day of a period from its xBRL-JSON end: the day before a
        midnight end, else the date as written."""
        day = sf.try_to_date(sf.substring(period, 1, 10))
        return sf.when(
            period.rlike(EsefParser.MIDNIGHT), sf.date_sub(day, 1)
        ).otherwise(day)

    @staticmethod
    def no_prefix(*, column: Column) -> Column:
        return sf.regexp_replace(column, EsefParser.PREFIX, "")

    @staticmethod
    def filed(*, filing: Column) -> tuple[Column, Column]:
        """The filing date and what it is: the publication date the site
        records, else the date the site added the filing."""
        text = EsefParser.text
        published = text(column=filing["published"])
        added = text(column=filing["date_added"])
        date = sf.try_to_date(sf.substring(sf.coalesce(published, added), 1, 10))
        source = sf.when(published.isNotNull(), sf.lit(EsefParser.PUBLISHED)).when(
            added.isNotNull(), sf.lit(EsefParser.DATE_ADDED)
        )
        return date, source

    @staticmethod
    def report_date() -> Column:
        """The period end of the report: the index entry's, else the one in the
        filing ID (LEI-YYYY-MM-DD-...)."""
        return sf.coalesce(
            sf.try_to_date(EsefParser.text(column=sf.col("filing.period_end"))),
            sf.try_to_date(sf.substring(sf.col("filing_id"), 22, 10)),
        )

    @staticmethod
    def reports(*, bronze: DataFrame) -> DataFrame:
        return bronze.where(
            (sf.col("dataset") == EsefParser.DATASET)
            & sf.col("entity_id").isNotNull()
            & sf.col("filing_id").isNotNull()
        )

    @staticmethod
    def facts(*, bronze: DataFrame, pipeline_version: int) -> DataFrame:
        """One silver.facts row per numeric fact of a report (with_index rows)."""
        parser = EsefParser
        doc = sf.from_json("content", XBRL_JSON)
        keep = ("file_path", "sha256", "ingest_run_id", "entity_id", "filing_id")
        # Parsed once, and only the namespaces and the facts kept before the
        # explode: the report text, or the whole parsed report with its text
        # blocks, beside the explode would be carried into every fact row.
        rows = (
            parser.reports(bronze=bronze)
            .select(*keep, "filing", doc.alias("doc"))
            .select(
                *keep,
                "filing",
                sf.col("doc.documentInfo.namespaces").alias("namespaces"),
                sf.col("doc.facts").alias("facts"),
            )
            .select(
                *keep,
                "filing",
                "namespaces",
                sf.explode("facts").alias("fact_id", "f"),
            )
        )

        def dimension(*, name: str) -> Column:
            return parser.text(
                column=sf.try_element_at(sf.col("f.dimensions"), sf.lit(name))
            )

        qname = dimension(name="concept")
        namespace = sf.try_element_at(
            sf.col("namespaces"), sf.substring_index(qname, ":", 1)
        )
        taxonomy = sf.lit(parser.CUSTOM_TAXONOMY)
        for name, pattern in reversed(parser.TAXONOMIES):
            taxonomy = sf.when(namespace.rlike(pattern), sf.lit(name)).otherwise(
                taxonomy
            )
        concept = parser.no_prefix(column=qname)
        unit = sf.regexp_replace(dimension(name="unit"), r"[^:/]+:", "")
        period = dimension(name="period")
        period_start = sf.when(
            period.contains("/"),
            sf.try_to_date(sf.substring(sf.substring_index(period, "/", 1), 1, 10)),
        )
        period_end = parser.inclusive_end(period=sf.substring_index(period, "/", -1))
        # Taxonomy-defined dimensions are QNames; the core ones have no prefix.
        axes = sf.map_filter(sf.col("f.dimensions"), lambda k, _: k.contains(":"))
        pairs = sf.transform(
            sf.map_entries(axes),
            lambda e: sf.concat(
                parser.no_prefix(column=e["key"]),
                sf.lit("="),
                parser.no_prefix(column=e["value"]),
            ),
        )
        dimensions = sf.nullif(sf.array_join(sf.array_sort(pairs), ";"), sf.lit(""))
        filed_date, _ = parser.filed(filing=sf.col("filing"))

        key_parts = {
            "entity_id": sf.col("entity_id"),
            "taxonomy": taxonomy,
            "concept": concept,
            "unit": unit,
            "period_start": period_start,
            "period_end": period_end,
            "accession_number": sf.col("filing_id"),
        }
        fact_key = sf.when(
            dimensions.isNull(), FactsParser.fact_key(**key_parts)
        ).otherwise(KeyHash.sha256(*key_parts.values(), dimensions))
        return rows.where(
            unit.isNotNull()
            & sf.coalesce(concept, sf.lit("")).rlike(r"^\w+$")
            & period_end.isNotNull()
            & (parser.no_prefix(column=dimension(name="entity")) == sf.col("entity_id"))
        ).select(
            fact_key.alias("fact_key"),
            sf.col("entity_id"),
            taxonomy.alias("taxonomy"),
            concept.alias("concept"),
            unit.alias("unit"),
            dimensions.alias("dimensions"),
            period_start.alias("period_start"),
            period_end.alias("period_end"),
            sf.col("filing_id").alias("accession_number"),
            # Null if it is not a number (the unreadable_value rule quarantines it).
            sf.col("f.value").try_cast("decimal(38,10)").alias("value"),
            sf.when(period_start.isNull(), sf.lit("instant"))
            .otherwise(sf.lit("duration"))
            .alias("period_type"),
            sf.lit(parser.FORM_TYPE).alias("form_type"),
            filed_date.alias("filed_date"),
            sf.lit(None).cast("int").alias("fiscal_year"),
            sf.lit(None).cast("string").alias("fiscal_period"),
            sf.lit(None).cast("string").alias("frame"),
            sf.lit(None).cast("string").alias("concept_label"),
            *parser.provenance(pipeline_version=pipeline_version),
        )

    @staticmethod
    def filings(*, bronze: DataFrame, pipeline_version: int) -> DataFrame:
        """One silver.filings row per report (with_index rows)."""
        parser = EsefParser
        text = parser.text
        filed_date, filed_source = parser.filed(filing=sf.col("filing"))
        nothing = sf.lit(None).cast("string")
        return parser.reports(bronze=bronze).select(
            sf.col("entity_id"),
            sf.col("filing_id").alias("accession_number"),
            sf.lit(parser.FORM_TYPE).alias("form_type"),
            sf.lit(parser.FORM_TYPE).alias("base_form"),
            sf.lit(False).alias("is_amendment"),
            filed_date.alias("filed_date"),
            filed_source.alias("filed_date_source"),
            sf.lit(None).cast("timestamp").alias("acceptance_at"),
            parser.report_date().alias("report_date"),
            nothing.alias("act"),
            nothing.alias("file_number"),
            nothing.alias("items"),
            sf.lit(None).cast("bigint").alias("size_bytes"),
            sf.lit(True).alias("is_xbrl"),
            sf.lit(True).alias("is_inline_xbrl"),
            sf.substring_index(text(column=sf.col("filing.report_url")), "/", -1).alias(
                "primary_document"
            ),
            nothing.alias("primary_doc_description"),
            sf.concat(
                sf.lit(parser.SITE), text(column=sf.col("filing.viewer_url"))
            ).alias("filing_url"),
            *parser.provenance(pipeline_version=pipeline_version),
        )

    @staticmethod
    def entities(*, bronze: DataFrame, pipeline_version: int) -> DataFrame:
        """One silver.entities row per report (with_index rows); the merge keeps
        the newest. The index gives only the name. The filing country is where a
        copy was filed, not the company's country, so country stays null."""
        parser = EsefParser
        nothing = sf.lit(None).cast("string")
        return parser.reports(bronze=bronze).select(
            sf.col("entity_id"),
            parser.text(column=sf.col("filing.entity_name")).alias("name"),
            sf.lit(None).cast("array<string>").alias("tickers"),
            sf.lit(None).cast("array<string>").alias("exchanges"),
            sf.date_format(parser.report_date(), "MMdd").alias("fiscal_year_end"),
            nothing.alias("entity_type"),
            nothing.alias("sic"),
            nothing.alias("sic_description"),
            nothing.alias("filer_category"),
            nothing.alias("state_of_incorporation"),
            nothing.alias("country"),
            sf.col("entity_id").alias("lei"),
            sf.lit(None)
            .cast("array<struct<name:string,from_date:date,to_date:date>>")
            .alias("former_names"),
            *parser.provenance(pipeline_version=pipeline_version),
        )


class ExchangeRatesParser(BronzeParser):
    """Turns bronze.ecb_exr files into silver.exchange_rates rows (ADR 15).

    A file is the ECB Data Portal's CSV of one year: a header line, then one
    line per currency and day. Each line is split by its file's header, so a
    column is found by name. Only the euro reference rates are kept: daily
    (FREQ D), against the euro, the spot reference rate (SP00), as published
    (A). A line whose value does not parse as a positive number states no rate
    (the portal writes NaN for a day without one) and is dropped.
    """

    @staticmethod
    def records(*, bronze: DataFrame) -> DataFrame:
        """Each line after the header, as a map from the header names to the
        line's fields: `r`. A line with another number of fields is skipped.

        The lines are exploded with nothing else computed from the file's text,
        and each joined to its file's header line afterwards. An expression of
        the text beside the explode (the header) would be evaluated again for
        every line: a year file has about 8,000 lines of 440 KB of text."""
        lines = bronze.where(sf.col("content").isNotNull()).select(
            "file_path",
            "sha256",
            "ingest_run_id",
            sf.posexplode(sf.split(sf.col("content"), r"\r?\n")).alias(
                "position", "line"
            ),
        )
        headers = lines.where(sf.col("position") == 0).select(
            "file_path", sf.split(sf.col("line"), ",").alias("header")
        )
        body = lines.where(sf.col("position") > 0).join(headers, "file_path")
        fields = sf.split(sf.col("line"), ",")
        # Inside the when, not after a filter: Spark may build the map before it
        # filters, and a map of a short line fails the query.
        record = sf.when(
            sf.size(fields) == sf.size(sf.col("header")),
            sf.map_from_arrays(sf.col("header"), fields),
        )
        return body.select(
            "file_path", "sha256", "ingest_run_id", record.alias("r")
        ).where(sf.col("r").isNotNull())

    @staticmethod
    def rates(*, bronze: DataFrame, pipeline_version: int) -> DataFrame:
        parser = ExchangeRatesParser

        def field(*, name: str) -> Column:
            return parser.text(column=sf.col("r")[name])

        rate = field(name="OBS_VALUE").try_cast("decimal(20,8)")
        return (
            parser.records(bronze=bronze)
            .where(
                (field(name="FREQ") == "D")
                & (field(name="CURRENCY_DENOM") == "EUR")
                & (field(name="EXR_TYPE") == "SP00")
                & (field(name="EXR_SUFFIX") == "A")
            )
            .select(
                field(name="CURRENCY").alias("currency"),
                sf.try_to_date(field(name="TIME_PERIOD")).alias("rate_date"),
                rate.alias("rate"),
                *parser.provenance(pipeline_version=pipeline_version),
            )
            .where(
                sf.col("currency").isNotNull()
                & sf.col("rate_date").isNotNull()
                & (sf.col("rate") > 0)
            )
        )
