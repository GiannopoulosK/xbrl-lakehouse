import logging

from pyspark.sql import Column, DataFrame, SparkSession, Window, functions as sf

from xbrl_lakehouse.common.keys import KeyHash
from xbrl_lakehouse.common.schemas import (
    CanonicalMetric,
    NullReason,
    PeriodType,
)
from xbrl_lakehouse.common.tables import TableDefinition
from xbrl_lakehouse.quality.rules import (
    CANDIDATE_FACT_RULES,
    CONFLICTING_VALUES,
    METRIC_NOT_REPORTED,
    REPORT_WITHOUT_OWN_YEAR,
)
from xbrl_lakehouse.quality.schemas import RuleResult
from xbrl_lakehouse.quality.service import QualityRecorder, QualityRunner
from xbrl_lakehouse.quality.tables import DQ_RESULTS
from xbrl_lakehouse.silver.parsers import EsefParser
from xbrl_lakehouse.silver.schemas import (
    MappingConfidence,
    MetricMapping,
    MetricResolution,
    MetricsConfig,
    MetricsResult,
)
from xbrl_lakehouse.silver.tables import (
    FACTS,
    FACTS_QUARANTINE,
    FILINGS,
    METRIC_MAPPING,
    METRIC_VALUES,
)

logger = logging.getLogger(__name__)


class MetricResolver:
    """Resolves silver.facts into one value per entity, metric, period and filing
    (ADR 8). Pure DataFrame transforms, tested locally on the fixtures.

    1. Annual facts: facts of annual reports whose period is a fiscal year.
    2. Candidates: annual facts of mapped concepts, joined to their mapping row.
    3. Hard quality rules quarantine bad candidates (ADR 9).
    4. Per key, the lowest priority present wins. One value at that priority is
       the metric value; more than one is a conflict: a null, and the facts go
       to quarantine.
    5. total_liabilities is derived where a filing reports none.
    6. Every metric of an annual report's own fiscal year that is still missing
       is an explicit null, not_reported.
    """

    ANNUAL_FORMS = ("10-K", "10-K/A", "10-KT", "10-KT/A", EsefParser.FORM_TYPE)
    # Forms whose own fiscal year must have every metric. Amendments are left
    # out: one that only adds Part III information reports no figures.
    ANNUAL_REPORTS = ("10-K", "10-KT", EsefParser.FORM_TYPE)
    # Annual reports of a whole fiscal year, which must cover their own year end.
    FULL_YEAR_REPORTS = ("10-K", EsefParser.FORM_TYPE)
    # A fiscal year is 52 or 53 weeks, or 12 months: about 365 days give or take 30.
    MIN_DAYS, MAX_DAYS = 335, 395
    KEY = ("entity_id", "canonical_metric", "period_start", "period_end")
    VALUE_KEY = (*KEY, "accession_number")
    DERIVATION = "liabilities_and_equity - total_equity"
    MAPPING_SCHEMA = (
        "mapping_id string, taxonomy string, concept string, dimensions string,"
        " canonical_metric string,"
        " entity_scope string, period_type string, unit_type string,"
        " sign_multiplier int, priority int, mapping_confidence string,"
        " mapping_rationale string, valid_from_year int, valid_to_year int,"
        " mapping_version int"
    )
    FACT_COLUMNS = (
        "fact_key",
        "entity_id",
        "taxonomy",
        "concept",
        "dimensions",
        "unit",
        "period_start",
        "period_end",
        "accession_number",
        "value",
        "form_type",
        "filed_date",
        "source_file_path",
        "file_sha256",
        "ingest_run_id",
        "pipeline_version",
    )

    @staticmethod
    def mapping_frame(*, spark: SparkSession, mapping: MetricMapping) -> DataFrame:
        """The mapping rows as a DataFrame with silver.metric_mapping's columns."""
        rows = [tuple(row.model_dump(mode="json").values()) for row in mapping.rows]
        return spark.createDataFrame(rows, MetricResolver.MAPPING_SCHEMA)

    @staticmethod
    def reversed_period() -> Column:
        """A duration that ends before it starts. False for instants."""
        return sf.coalesce(sf.col("period_end") < sf.col("period_start"), sf.lit(False))

    @staticmethod
    def annual_facts(*, facts: DataFrame) -> DataFrame:
        """Facts of annual reports for a whole fiscal year: durations of about a
        year, and instants on the last day of such a duration of the entity.

        A 10-K also carries quarterly figures and balance sheet dates that are
        not a year end; these are left out.

        A duration that ends before it starts is kept, so the hard rule
        period_end_before_start quarantines it instead of it vanishing here.

        The fiscal year ends come from facts without dimensions, the entity's
        own totals; a fact with dimensions is kept on those dates (ADR 12).
        """
        annual = facts.where(sf.col("form_type").isin(*MetricResolver.ANNUAL_FORMS))
        days = sf.datediff("period_end", "period_start") + 1
        durations = annual.where(
            (sf.col("period_type") == "duration")
            & (
                days.between(MetricResolver.MIN_DAYS, MetricResolver.MAX_DAYS)
                | MetricResolver.reversed_period()
            )
        )
        year_ends = (
            durations.where(
                ~MetricResolver.reversed_period() & sf.col("dimensions").isNull()
            )
            .select("entity_id", "period_end")
            .distinct()
        )
        instants = annual.where(sf.col("period_type") == "instant").join(
            year_ends, ["entity_id", "period_end"], "left_semi"
        )
        return durations.unionByName(instants)

    @staticmethod
    def valid_in(*, year: Column, mapping: str) -> Column:
        """Whether the mapping row aliased `mapping` applies to `year`."""
        valid_from = sf.col(f"{mapping}.valid_from_year")
        valid_to = sf.col(f"{mapping}.valid_to_year")
        return (valid_from.isNull() | (year >= valid_from)) & (
            valid_to.isNull() | (year <= valid_to)
        )

    @staticmethod
    def candidates(*, annual: DataFrame, mapping: DataFrame) -> DataFrame:
        """Annual facts of mapped concepts, one row per fact and mapping row that
        applies to it: to its entity, to the year of its period end, and to its
        dimensions. A row without dimensions takes only facts without them, the
        totals; a row that names a member takes only that member (ADR 12).

        A company-specific row replaces the global rows of its metric: where one
        applies to an entity and year, no global row of that metric does, even
        if the company-specific concept is not reported that year. A wrong
        global concept (Exxon's Revenues, ADR 8) is then never used as a
        fallback; the metric is not_reported instead.

        `parent_equity` is the filing's StockholdersEquity for the same date, if it
        is a candidate too, and `noncontrolling_interest` its MinorityInterest, for
        the rule total_equity_below_parent. `net_income_reported` says whether the
        filing has a NetIncomeLoss candidate for the period, and `profit_loss` and
        `noncontrolling_income` are its ProfitLoss and the non-controlling
        interests' share of it, for the rule net_income_not_verified.
        """
        f, m = annual.alias("f"), mapping.alias("m")
        year = sf.year(sf.col("f.period_end"))
        joined = f.join(
            m,
            (sf.col("f.taxonomy") == sf.col("m.taxonomy"))
            & (sf.col("f.concept") == sf.col("m.concept"))
            & sf.col("f.dimensions").eqNullSafe(sf.col("m.dimensions"))
            & (
                sf.col("m.entity_scope").isNull()
                | (sf.col("m.entity_scope") == sf.col("f.entity_id"))
            )
            & MetricResolver.valid_in(year=year, mapping="m"),
        )
        scoped = mapping.where(sf.col("entity_scope").isNotNull()).alias("s")
        overridden = joined.join(
            scoped,
            sf.col("m.entity_scope").isNull()
            & (sf.col("s.entity_scope") == sf.col("f.entity_id"))
            & (sf.col("s.canonical_metric") == sf.col("m.canonical_metric"))
            & MetricResolver.valid_in(year=year, mapping="s"),
            "left_anti",
        )
        selected = overridden.select(
            *(sf.col(f"f.{c}") for c in MetricResolver.FACT_COLUMNS),
            sf.col("f.period_type"),
            sf.col("m.mapping_id"),
            sf.col("m.canonical_metric"),
            sf.col("m.period_type").alias("mapping_period_type"),
            sf.col("m.unit_type"),
            sf.col("m.sign_multiplier"),
            sf.col("m.priority"),
            sf.col("m.mapping_confidence"),
            sf.col("m.mapping_version"),
            sf.col("m.entity_scope"),
        )
        minority = (
            annual.where(
                (sf.col("taxonomy") == "us-gaap")
                & (sf.col("concept") == "MinorityInterest")
                & sf.col("dimensions").isNull()
            )
            .groupBy("entity_id", "period_end", "accession_number")
            .agg(sf.max("value").alias("noncontrolling_interest"))
        )
        income = (
            annual.where(
                (sf.col("taxonomy") == "us-gaap")
                & sf.col("dimensions").isNull()
                & sf.col("period_start").isNotNull()
            )
            .groupBy("entity_id", "period_start", "period_end", "accession_number")
            .agg(
                MetricResolver.of_concept(concept="ProfitLoss").alias("profit_loss"),
                sf.coalesce(
                    MetricResolver.of_concept(
                        concept="NetIncomeLossAttributableToNoncontrollingInterest"
                    ),
                    MetricResolver.of_concept(
                        concept="NetIncomeLossAttributableToRedeemableNoncontrollingInterest"
                    )
                    + MetricResolver.of_concept(
                        concept="NetIncomeLossAttributableToNonredeemableNoncontrollingInterest"
                    ),
                ).alias("noncontrolling_income"),
            )
        )
        key = Window.partitionBy(*MetricResolver.VALUE_KEY)
        return (
            selected.withColumns(
                {
                    "parent_equity": sf.max(
                        sf.when(
                            sf.col("concept") == "StockholdersEquity", sf.col("value")
                        )
                    ).over(key),
                    "net_income_reported": sf.max(
                        sf.col("concept") == "NetIncomeLoss"
                    ).over(key),
                }
            )
            .join(minority, ["entity_id", "period_end", "accession_number"], "left")
            .join(
                income,
                ["entity_id", "period_start", "period_end", "accession_number"],
                "left",
            )
        )

    @staticmethod
    def of_concept(*, concept: str) -> Column:
        """In an aggregation over facts: the value of `concept`, null without it."""
        return sf.max(sf.when(sf.col("concept") == concept, sf.col("value")))

    @staticmethod
    def metric_value_key(
        *,
        entity_id: Column,
        canonical_metric: Column,
        period_start: Column,
        period_end: Column,
        accession_number: Column,
    ) -> Column:
        """SHA-256 of entity, metric, period and filing: one value per key. A
        missing start hashes as empty."""
        return KeyHash.sha256(
            entity_id, canonical_metric, period_start, period_end, accession_number
        )

    @staticmethod
    def value_row(
        *,
        rows: DataFrame,
        value: Column,
        null_reason: Column,
        mapping_version: int,
        **overrides: Column,
    ) -> DataFrame:
        """rows as silver.metric_values rows. Columns not given are taken from
        rows by name."""
        columns: dict[str, Column] = {
            "metric_value_key": MetricResolver.metric_value_key(
                entity_id=sf.col("entity_id"),
                canonical_metric=sf.col("canonical_metric"),
                period_start=sf.col("period_start"),
                period_end=sf.col("period_end"),
                accession_number=sf.col("accession_number"),
            ),
            "entity_id": sf.col("entity_id"),
            "canonical_metric": sf.col("canonical_metric"),
            "period_type": sf.col("period_type"),
            "period_start": sf.col("period_start"),
            "period_end": sf.col("period_end"),
            "accession_number": sf.col("accession_number"),
            "value": value.cast("decimal(38,10)"),
            "unit": sf.col("unit"),
            "null_reason": null_reason.cast("string"),
            "is_derived": sf.lit(False),
            "derived_from": sf.lit(None).cast("string"),
            "mapping_id": sf.col("mapping_id"),
            "taxonomy": sf.col("taxonomy"),
            "concept": sf.col("concept"),
            "dimensions": sf.col("dimensions"),
            "mapping_confidence": sf.col("mapping_confidence"),
            "mapping_version": sf.lit(mapping_version).cast("int"),
            "fact_key": sf.col("fact_key"),
            "form_type": sf.col("form_type"),
            "filed_date": sf.col("filed_date"),
            "source_file_path": sf.col("source_file_path"),
            "file_sha256": sf.col("file_sha256"),
            "ingest_run_id": sf.col("ingest_run_id"),
            "pipeline_version": sf.col("pipeline_version").cast("int"),
        }
        columns.update(overrides)
        return rows.select(*(column.alias(name) for name, column in columns.items()))

    @staticmethod
    def best_priority(*, candidates: DataFrame) -> DataFrame:
        """Per value key, the candidates at the lowest priority present, with
        `_signed`: the value with the metric's sign, and `_values`: how many
        different signed values (and units) they hold."""
        key = Window.partitionBy(*MetricResolver.VALUE_KEY)
        signed = sf.when(sf.col("sign_multiplier") == -1, -sf.col("value")).otherwise(
            sf.col("value")
        )
        return (
            candidates.withColumn("_signed", signed)
            .withColumn("_best", sf.min("priority").over(key))
            .where(sf.col("priority") == sf.col("_best"))
            .withColumn(
                "_values",
                sf.size(sf.collect_set(sf.struct("_signed", "unit")).over(key)),
            )
        )

    @staticmethod
    def resolve_values(
        *, candidates: DataFrame, mapping_version: int
    ) -> tuple[DataFrame, DataFrame]:
        """Metric values and conflicts from candidates that passed the rules.
        Returns the value rows (a conflict is a null) and the conflicting facts."""
        best = MetricResolver.best_priority(candidates=candidates)
        first = Window.partitionBy(*MetricResolver.VALUE_KEY).orderBy("fact_key")
        one = best.withColumn("_rank", sf.row_number().over(first)).where(
            sf.col("_rank") == 1
        )
        agreed = sf.col("_values") == 1
        resolved = MetricResolver.value_row(
            rows=one,
            value=sf.when(agreed, sf.col("_signed")),
            null_reason=sf.when(~agreed, sf.lit(NullReason.CONFLICT.value)),
            mapping_version=mapping_version,
            unit=sf.when(agreed, sf.col("unit")),
            fact_key=sf.when(agreed, sf.col("fact_key")),
        )
        conflicting = best.where(~agreed).select(
            *MetricResolver.FACT_COLUMNS,
            "mapping_id",
            "canonical_metric",
            sf.lit(CONFLICTING_VALUES.rule_id).alias("rule_id"),
            sf.concat(
                sf.col("_values").cast("string"),
                sf.lit(" different values at priority "),
                sf.col("priority").cast("string"),
            ).alias("reason"),
        )
        return resolved, conflicting

    @staticmethod
    def derive_liabilities(*, values: DataFrame, mapping_version: int) -> DataFrame:
        """total_liabilities = liabilities_and_equity - total_equity, for each
        filing and balance sheet date with both and no total_liabilities row
        (a reported value or a conflict). Flagged is_derived, medium confidence.
        Provenance is that of the liabilities_and_equity fact.
        """
        totals = CanonicalMetric.LIABILITIES_AND_EQUITY.value
        equity = CanonicalMetric.TOTAL_EQUITY.value
        liabilities = CanonicalMetric.TOTAL_LIABILITIES.value

        def of(*, metric: str, column: str) -> Column:
            return sf.max(sf.when(sf.col("canonical_metric") == metric, sf.col(column)))

        carried = (
            "unit",
            "mapping_id",
            "form_type",
            "filed_date",
            "source_file_path",
            "file_sha256",
            "ingest_run_id",
            "pipeline_version",
        )
        per_date = (
            values.where(sf.col("period_type") == PeriodType.INSTANT.value)
            .groupBy("entity_id", "period_end", "accession_number")
            .agg(
                of(metric=totals, column="value").alias("value"),
                *(of(metric=totals, column=c).alias(c) for c in carried),
                of(metric=equity, column="value").alias("equity_value"),
                of(metric=equity, column="unit").alias("equity_unit"),
                of(metric=equity, column="mapping_id").alias("equity_mapping_id"),
                sf.max(sf.col("canonical_metric") == liabilities).alias("_reported"),
            )
        )
        derivable = per_date.where(
            sf.col("value").isNotNull()
            & sf.col("equity_value").isNotNull()
            & (sf.col("unit") == sf.col("equity_unit"))
            & ~sf.col("_reported")
        ).withColumns(
            {
                "canonical_metric": sf.lit(liabilities),
                "period_type": sf.lit(PeriodType.INSTANT.value),
                "period_start": sf.lit(None).cast("date"),
            }
        )
        nothing = sf.lit(None).cast("string")
        return MetricResolver.value_row(
            rows=derivable,
            value=sf.col("value") - sf.col("equity_value"),
            null_reason=sf.lit(None),
            mapping_version=mapping_version,
            is_derived=sf.lit(True),
            derived_from=sf.concat(
                sf.col("mapping_id"), sf.lit(" - "), sf.col("equity_mapping_id")
            ),
            mapping_id=nothing,
            taxonomy=nothing,
            concept=nothing,
            dimensions=nothing,
            mapping_confidence=sf.lit(MappingConfidence.MEDIUM.value),
            fact_key=nothing,
        )

    @staticmethod
    def annual_reports(*, annual: DataFrame, filings: DataFrame) -> DataFrame:
        """Original annual reports (10-K, 10-KT) that have annual facts, with
        `own_year`: whether any of those facts ends on the report date, the
        fiscal year end. Filings from before XBRL have no facts and are left out.

        An amendment counts in place of an original without facts: the first one
        with facts for that report date. Capital One filed its FY2010 10-K without
        XBRL and the same report as a 10-K/A with XBRL six days later. Other
        amendments are not expected to be complete: one may add only Part III.

        A short transition-period 10-KT has no annual facts for its own period,
        only the prior years it compares with. A 10-K without them would mean
        EDGAR's report date is not the period end its facts use.
        """
        with_facts = filings.where(
            sf.col("base_form").isin(*MetricResolver.ANNUAL_REPORTS)
            & sf.col("report_date").isNotNull()
        ).join(
            annual.select("entity_id", "accession_number").distinct(),
            ["entity_id", "accession_number"],
            "left_semi",
        )
        first = Window.partitionBy("entity_id", "report_date").orderBy(
            "is_amendment", "filed_date", "accession_number"
        )
        reports = (
            with_facts.withColumn("_rank", sf.row_number().over(first))
            .where(~sf.col("is_amendment") | (sf.col("_rank") == 1))
            .drop("_rank")
        )
        own_year = (
            annual.where(~MetricResolver.reversed_period())
            .select(
                "entity_id",
                "accession_number",
                sf.col("period_end").alias("report_date"),
            )
            .distinct()
            .withColumn("_own_year", sf.lit(True))
        )
        return (
            reports.join(
                own_year, ["entity_id", "accession_number", "report_date"], "left"
            )
            .withColumn("own_year", sf.coalesce(sf.col("_own_year"), sf.lit(False)))
            .drop("_own_year")
        )

    @staticmethod
    def expected(*, reports: DataFrame) -> DataFrame:
        """Every metric of every annual report with facts for its own fiscal year
        end (`annual_reports`): the values a complete report has."""
        spark = reports.sparkSession
        metrics = spark.createDataFrame(
            [(m.value, m.period_type.value) for m in CanonicalMetric],
            "canonical_metric string, period_type string",
        )
        return (
            reports.where(sf.col("own_year"))
            .crossJoin(metrics)
            .select(
                "entity_id",
                "canonical_metric",
                "period_type",
                sf.lit(None).cast("date").alias("period_start"),
                sf.col("report_date").alias("period_end"),
                "accession_number",
                "form_type",
                "filed_date",
                "pipeline_version",
            )
        )

    @staticmethod
    def not_reported(
        *, expected: DataFrame, values: DataFrame, mapping_version: int
    ) -> DataFrame:
        """Explicit nulls for the expected values no row covers."""
        key = ["entity_id", "canonical_metric", "period_end", "accession_number"]
        missing = expected.join(values.select(*key), key, "left_anti")
        nothing = sf.lit(None).cast("string")
        return MetricResolver.value_row(
            rows=missing,
            value=sf.lit(None),
            null_reason=sf.lit(NullReason.NOT_REPORTED.value),
            mapping_version=mapping_version,
            unit=nothing,
            mapping_id=nothing,
            taxonomy=nothing,
            concept=nothing,
            dimensions=nothing,
            mapping_confidence=nothing,
            fact_key=nothing,
            source_file_path=nothing,
            file_sha256=nothing,
            ingest_run_id=nothing,
        )

    @staticmethod
    def resolve(
        *,
        facts: DataFrame,
        filings: DataFrame,
        mapping: DataFrame,
        mapping_version: int,
    ) -> MetricResolution:
        """Every step, from facts and filings of one pipeline version."""
        annual = MetricResolver.annual_facts(facts=facts)
        candidates = MetricResolver.candidates(annual=annual, mapping=mapping)
        passing, rejected = QualityRunner.apply(
            rows=candidates, rules=CANDIDATE_FACT_RULES
        )
        resolved, conflicting = MetricResolver.resolve_values(
            candidates=passing, mapping_version=mapping_version
        )
        derived = MetricResolver.derive_liabilities(
            values=resolved, mapping_version=mapping_version
        )
        values = resolved.unionByName(derived)
        reports = MetricResolver.annual_reports(annual=annual, filings=filings)
        expected = MetricResolver.expected(reports=reports)
        values = values.unionByName(
            MetricResolver.not_reported(
                expected=expected, values=values, mapping_version=mapping_version
            )
        )
        quarantine = rejected.select(
            *MetricResolver.FACT_COLUMNS,
            "mapping_id",
            "canonical_metric",
            "rule_id",
            "reason",
        ).unionByName(conflicting)
        quarantine = quarantine.select(
            "rule_id",
            "reason",
            "canonical_metric",
            "mapping_id",
            *MetricResolver.FACT_COLUMNS,
        )
        return MetricResolution(
            candidates=candidates,
            values=values,
            quarantine=quarantine,
            expected=expected,
            reports=reports,
        )


class MetricsBuilder:
    """The metrics task: loads the mapping CSV into silver.metric_mapping, then
    rebuilds silver.metric_values and silver.facts_quarantine for the pipeline
    version, and records the quality results in ops.dq_results (ADR 8, ADR 9).

    A full rebuild, not a merge: the inputs are small, a mapping change touches
    any value, and replaying a run writes the same rows.
    """

    def __init__(self, *, spark: SparkSession, config: MetricsConfig) -> None:
        self._spark = spark
        self._config = config

    def build(self) -> MetricsResult:
        spark, config = self._spark, self._config
        for table in (METRIC_MAPPING, METRIC_VALUES, FACTS_QUARANTINE):
            table.create(spark=spark, full_name=config.table(table=table))

        mapping = MetricMapping.load()
        mapping_rows = MetricResolver.mapping_frame(spark=spark, mapping=mapping)
        self.replace(
            rows=mapping_rows,
            table=METRIC_MAPPING,
            where=f"mapping_version = {mapping.version}",
        )

        version = config.pipeline_version
        current = sf.col("pipeline_version") == version
        resolution = MetricResolver.resolve(
            facts=spark.table(config.table(table=FACTS)).where(current),
            filings=spark.table(config.table(table=FILINGS)).where(current),
            mapping=mapping_rows,
            mapping_version=mapping.version,
        )
        this_version = f"pipeline_version = {version}"
        self.replace(rows=resolution.values, table=METRIC_VALUES, where=this_version)
        self.replace(
            rows=resolution.quarantine, table=FACTS_QUARANTINE, where=this_version
        )

        result = self.summarize(mapping=mapping)
        QualityRecorder(spark=spark, table=config.ops_table(table=DQ_RESULTS)).record(
            run_id=config.run_id,
            results=self.rule_results(resolution=resolution, result=result),
            pipeline_version=version,
        )
        return result

    def replace(self, *, rows: DataFrame, table: TableDefinition, where: str) -> None:
        """Replace the table's rows that match `where` with `rows`."""
        name = self._config.table(table=table)
        columns = self._spark.table(name).columns
        rows.select(*columns).write.mode("overwrite").option(
            "replaceWhere", where
        ).saveAsTable(name)

    def summarize(self, *, mapping: MetricMapping) -> MetricsResult:
        """Counts read back from the written tables."""
        config = self._config
        current = sf.col("pipeline_version") == config.pipeline_version
        values = self._spark.table(config.table(table=METRIC_VALUES)).where(current)
        counts = values.groupBy("null_reason", "is_derived").count().collect()
        result = MetricsResult(
            mapping_version=mapping.version, mapping_rows=len(mapping.rows)
        )
        for row in counts:
            if row["null_reason"]:
                result.nulls[row["null_reason"]] = (
                    result.nulls.get(row["null_reason"], 0) + row["count"]
                )
            else:
                result.values += row["count"]
                if row["is_derived"]:
                    result.derived += row["count"]
        result.quarantined = (
            self._spark.table(config.table(table=FACTS_QUARANTINE))
            .where(current)
            .count()
        )
        return result

    def rule_results(
        self, *, resolution: MetricResolution, result: MetricsResult
    ) -> list[RuleResult]:
        quarantine = self._spark.table(
            self._config.table(table=FACTS_QUARANTINE)
        ).where(sf.col("pipeline_version") == self._config.pipeline_version)
        failed = {
            row["rule_id"]: row["count"]
            for row in quarantine.groupBy("rule_id").count().collect()
        }
        candidates = resolution.candidates.count()
        results = [
            QualityRecorder.result(
                rule=rule.spec,
                failed=failed.get(rule.spec.rule_id, 0),
                checked=candidates,
            )
            for rule in CANDIDATE_FACT_RULES
        ]
        results.append(
            QualityRecorder.result(
                rule=CONFLICTING_VALUES,
                failed=result.nulls.get(NullReason.CONFLICT.value, 0),
                checked=result.values + sum(result.nulls.values()),
            )
        )
        results.append(
            QualityRecorder.result(
                rule=METRIC_NOT_REPORTED,
                failed=result.nulls.get(NullReason.NOT_REPORTED.value, 0),
                checked=resolution.expected.count(),
            )
        )
        ten_ks = resolution.reports.where(
            sf.col("base_form").isin(*MetricResolver.FULL_YEAR_REPORTS)
        )
        results.append(
            QualityRecorder.result(
                rule=REPORT_WITHOUT_OWN_YEAR,
                failed=ten_ks.where(~sf.col("own_year")).count(),
                checked=ten_ks.count(),
            )
        )
        return results
