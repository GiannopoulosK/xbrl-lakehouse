from collections.abc import Sequence
from datetime import date

from xbrl_lakehouse.api.errors import UnknownCompanyError, UnknownFactError
from xbrl_lakehouse.api.protocols import GoldReader
from xbrl_lakehouse.api.schemas import (
    Company,
    ComparedValue,
    CoverageCell,
    CurrencyChoice,
    FinancialValue,
    Lineage,
    LineageFact,
    LineageFile,
    LineageFiling,
    LineageMapping,
    LineageValue,
    Metric,
    ValueVersion,
)
from xbrl_lakehouse.common.schemas import CanonicalMetric


class GoldRepository:
    """The API's queries. They read Gold only, whose columns are a contract
    (ADR 19), on the SQL warehouse or from its copy in Postgres (ADR 22), so the SQL
    must mean the same on both. Everything a caller sends is bound as a parameter;
    only the schema name and fixed fragments are put into the text."""

    COMPANIES = """
        SELECT entity_id AS id, name, filer_name, ticker, country,
               reporting_standard, fiscal_year_end, sic_description AS industry
        FROM {gold}.dim_company
        ORDER BY name
    """

    LATEST = """
        SELECT history_key FROM {gold}.fct_financials WHERE entity_id = :company
    """

    # What a reader would have used on that date (ADR 10).
    AS_OF = """
        SELECT h.history_key
        FROM {gold}.financials_as_of(:as_of) AS a
        JOIN {gold}.fct_financials_history AS h
          ON h.entity_id = a.entity_id AND h.metric = a.metric
         AND h.period_end = a.period_end AND h.version_seq = a.version_seq
        WHERE a.entity_id = :company
    """

    # The original only counts once it was public, so on an earlier date a value
    # is not called revised. The rate depends on the period and the currency, not
    # on the version, so the comparison mart's rate holds for an earlier one too.
    FINANCIALS = """
        WITH chosen AS ({chosen})
        SELECT h.history_key AS fact_id, h.metric, h.fiscal_year_label AS fiscal_year,
               h.period_type, h.period_start, h.period_end,
               {value} AS value, {original_value} AS original_value,
               {currency} AS currency, {null_reason} AS null_reason,
               coalesce(o.value IS NOT NULL AND h.value IS DISTINCT FROM o.value, false)
                 AS is_revised,
               r.eur_rate, r.rate_basis,
               h.accession_number, h.form_type, h.filed_date, h.filing_url
        FROM chosen
        JOIN {gold}.fct_financials_history AS h ON h.history_key = chosen.history_key
        JOIN {gold}.dim_metric AS m ON m.metric = h.metric
        LEFT JOIN {gold}.fct_financials_original AS o
          ON o.entity_id = h.entity_id AND o.metric = h.metric
         AND o.period_end = h.period_end{original_public}
        LEFT JOIN {gold}.mart_company_comparison AS r
          ON r.entity_id = h.entity_id AND r.metric = h.metric
         AND r.period_end = h.period_end AND r.currency = h.currency
        WHERE {filters}
        ORDER BY h.metric, h.period_end
    """

    COMPARE = """
        SELECT h.entity_id AS company_id, h.metric,
               h.fiscal_year_label AS fiscal_year,
               h.period_type, h.period_start, h.period_end,
               {value} AS value, {currency} AS currency,
               {null_reason} AS null_reason, h.is_revised,
               h.eur_rate, h.rate_basis,
               h.accession_number, h.filed_date, h.filing_url,
               f.history_key AS fact_id
        FROM {gold}.mart_company_comparison AS h
        JOIN {gold}.fct_financials AS f ON f.financial_key = h.financial_key
        JOIN {gold}.dim_metric AS m ON m.metric = h.metric
        WHERE {filters}
        ORDER BY h.metric, h.fiscal_year_label, h.entity_id
    """

    LINEAGE = """
        SELECT h.*, p.mapping_rationale
        FROM {gold}.fct_financials_history AS h
        LEFT JOIN {gold}.dim_mapping AS p
          ON p.mapping_id = h.mapping_id AND p.mapping_version = h.mapping_version
        WHERE h.history_key = :fact
    """

    HISTORY = """
        SELECT h.history_key AS fact_id, h.metric, h.fiscal_year_label AS fiscal_year,
               h.period_end, h.version_seq AS version, h.value, h.currency,
               h.null_reason, h.value_changed, h.is_primary_period AS is_own_year,
               h.form_type, h.is_amendment, h.accession_number, h.filed_date,
               h.filing_url
        FROM {gold}.fct_financials_history AS h
        JOIN {gold}.dim_metric AS m ON m.metric = h.metric
        WHERE h.entity_id = :company AND {filters}
        ORDER BY h.metric, h.period_end, h.version_seq
    """

    # A company that changed its year end can have two years with one label; like
    # the comparison, coverage shows the later one (ADR 24).
    COVERAGE = """
        SELECT h.entity_id AS company_id, h.metric,
               h.fiscal_year_label AS fiscal_year, h.coverage_status AS status,
               h.null_reason, h.filled_later, h.concept, h.concept_changed,
               h.mapping_confidence, h.filing_url
        FROM (
            SELECT c.*, max(c.period_end) OVER (
                       PARTITION BY c.entity_id, c.fiscal_year_label
                   ) AS year_end
            FROM {gold}.rpt_mapping_coverage AS c
        ) AS h
        JOIN {gold}.dim_metric AS m ON m.metric = h.metric
        WHERE h.period_end = h.year_end AND {filters}
        ORDER BY h.entity_id, h.metric, h.fiscal_year_label
    """

    METRICS = """
        SELECT metric, definition, period_type, role FROM {gold}.dim_metric
    """

    def __init__(self, *, reader: GoldReader, gold: str) -> None:
        self._reader = reader
        self._gold = gold

    def companies(self) -> list[Company]:
        rows = self._reader.query(
            statement=self.COMPANIES.format(gold=self._gold), parameters={}
        )
        return [Company.model_validate(row) for row in rows]

    def company(self, *, company_id: str) -> Company:
        for company in self.companies():
            if company.id == company_id:
                return company
        raise UnknownCompanyError(f"no company {company_id}")

    def financials(
        self,
        *,
        company_id: str,
        metrics: Sequence[CanonicalMetric],
        from_year: int | None,
        to_year: int | None,
        as_of: date | None,
        currency: CurrencyChoice,
    ) -> list[FinancialValue]:
        """The latest values, or those known on as_of; the core metrics unless
        metrics names some."""
        filters, parameters = self._filters(
            metrics=metrics, from_year=from_year, to_year=to_year
        )
        parameters["company"] = company_id
        if as_of is not None:
            parameters["as_of"] = as_of
        statement = self.FINANCIALS.format(
            gold=self._gold,
            chosen=(self.LATEST if as_of is None else self.AS_OF).format(
                gold=self._gold
            ),
            original_public="" if as_of is None else " AND o.filed_date <= :as_of",
            original_value=self._amount(
                column="o.value", rate="r.eur_rate", currency=currency
            ),
            filters=" AND ".join(filters),
            **self._value_columns(rate="r.eur_rate", currency=currency),
        )
        rows = self._reader.query(statement=statement, parameters=parameters)
        return [FinancialValue.model_validate(row) for row in rows]

    def compare(
        self,
        *,
        company_ids: Sequence[str],
        metrics: Sequence[CanonicalMetric],
        from_year: int | None,
        to_year: int | None,
        currency: CurrencyChoice,
    ) -> list[ComparedValue]:
        """The latest values of some companies; the core metrics unless metrics
        names some."""
        filters, parameters = self._filters(
            metrics=metrics, from_year=from_year, to_year=to_year
        )
        markers = self._bind(name="company", values=company_ids, parameters=parameters)
        statement = self.COMPARE.format(
            gold=self._gold,
            filters=" AND ".join([f"h.entity_id IN ({markers})", *filters]),
            **self._value_columns(rate="h.eur_rate", currency=currency),
        )
        rows = self._reader.query(statement=statement, parameters=parameters)
        return [ComparedValue.model_validate(row) for row in rows]

    def history(
        self,
        *,
        company_id: str,
        metrics: Sequence[CanonicalMetric],
        from_year: int | None,
        to_year: int | None,
    ) -> list[ValueVersion]:
        """Every filing's version of each value, oldest first."""
        filters, parameters = self._filters(
            metrics=metrics, from_year=from_year, to_year=to_year
        )
        parameters["company"] = company_id
        rows = self._reader.query(
            statement=self.HISTORY.format(
                gold=self._gold, filters=" AND ".join(filters)
            ),
            parameters=parameters,
        )
        return [ValueVersion.model_validate(row) for row in rows]

    def coverage(
        self,
        *,
        metrics: Sequence[CanonicalMetric],
        from_year: int | None,
        to_year: int | None,
    ) -> list[CoverageCell]:
        filters, parameters = self._filters(
            metrics=metrics, from_year=from_year, to_year=to_year
        )
        rows = self._reader.query(
            statement=self.COVERAGE.format(
                gold=self._gold, filters=" AND ".join(filters)
            ),
            parameters=parameters,
        )
        return [CoverageCell.model_validate(row) for row in rows]

    def metrics(self) -> list[Metric]:
        """In the order CanonicalMetric lists them: income statement first."""
        rows = self._reader.query(
            statement=self.METRICS.format(gold=self._gold), parameters={}
        )
        found = [Metric.model_validate(row) for row in rows]
        order = list(CanonicalMetric)
        return sorted(found, key=lambda m: order.index(m.metric))

    def lineage(self, *, fact_id: str) -> Lineage:
        rows = self._reader.query(
            statement=self.LINEAGE.format(gold=self._gold), parameters={"fact": fact_id}
        )
        if not rows:
            raise UnknownFactError(f"no fact {fact_id}")
        row = rows[0]
        return Lineage(
            fact_id=fact_id,
            company=self.company(company_id=str(row["entity_id"])),
            value=LineageValue.model_validate(
                row
                | {
                    "fiscal_year": row["fiscal_year_label"],
                    "version": row["version_seq"],
                }
            ),
            mapping=LineageMapping.model_validate(
                row
                | {
                    "confidence": row["mapping_confidence"],
                    "rationale": row["mapping_rationale"],
                }
            ),
            fact=LineageFact.model_validate(row) if row["fact_key"] else None,
            filing=LineageFiling.model_validate(row | {"url": row["filing_url"]}),
            file=LineageFile.model_validate(
                row | {"path": row["source_file_path"], "sha256": row["file_sha256"]}
            )
            if row["source_file_path"]
            else None,
        )

    @classmethod
    def _filters(
        cls,
        *,
        metrics: Sequence[CanonicalMetric],
        from_year: int | None,
        to_year: int | None,
    ) -> tuple[list[str], dict[str, str | int | date]]:
        """The WHERE conditions the endpoints share, and their parameters."""
        parameters: dict[str, str | int | date] = {}
        if metrics:
            markers = cls._bind(name="metric", values=metrics, parameters=parameters)
            filters = [f"h.metric IN ({markers})"]
        else:
            filters = ["m.role = 'core'"]
        if from_year is not None:
            filters.append("h.fiscal_year_label >= :from_year")
            parameters["from_year"] = from_year
        if to_year is not None:
            filters.append("h.fiscal_year_label <= :to_year")
            parameters["to_year"] = to_year
        return filters, parameters

    @staticmethod
    def _bind(
        *, name: str, values: Sequence[str], parameters: dict[str, str | int | date]
    ) -> str:
        """Adds one parameter per value and returns their markers for an IN list."""
        names = [f"{name}_{i}" for i in range(len(values))]
        parameters.update((n, str(v)) for n, v in zip(names, values, strict=True))
        return ", ".join(f":{n}" for n in names)

    @staticmethod
    def _amount(*, column: str, rate: str, currency: CurrencyChoice) -> str:
        if currency is CurrencyChoice.EUR:
            return f"CAST({column} / {rate} AS DECIMAL(38, 2))"
        return column

    @classmethod
    def _value_columns(cls, *, rate: str, currency: CurrencyChoice) -> dict[str, str]:
        """The value, currency and null reason expressions, in the currency asked
        for. `h` is the table with the reported value."""
        columns = {
            "value": cls._amount(column="h.value", rate=rate, currency=currency),
            "currency": "h.currency",
            "null_reason": "h.null_reason",
        }
        if currency is CurrencyChoice.EUR:
            columns["currency"] = "CASE WHEN h.value IS NOT NULL THEN 'EUR' END"
            columns["null_reason"] = (
                f"CASE WHEN h.value IS NOT NULL AND {rate} IS NULL"
                " THEN 'no_exchange_rate' ELSE h.null_reason END"
            )
        return columns
