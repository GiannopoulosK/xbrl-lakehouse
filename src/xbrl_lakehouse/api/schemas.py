from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer

from xbrl_lakehouse.common.schemas import CanonicalMetric, PeriodType

# A JSON number, not the string Pydantic writes for a Decimal. A double holds 15
# significant digits: any amount below ten trillion to the cent.
Number = Annotated[Decimal, PlainSerializer(float, return_type=float, when_used="json")]

CompanyId = Annotated[
    str,
    Field(
        pattern=r"^(\d{10}|[A-Z0-9]{18}\d{2})$",
        description="CIK, 10 digits, for a US company; LEI for an EU one",
        examples=["0000320193", "549300DAQ1CVT6CXN342"],
    ),
]


class CurrencyChoice(StrEnum):
    """The currency values are returned in."""

    # As the company reported them.
    REPORTING = "reporting"
    # Converted at ECB rates: closing for a balance sheet value, the year's average
    # for an income statement one (ADR 15).
    EUR = "EUR"


class ValueNullReason(StrEnum):
    """Why a value is null: Gold's reasons, and one the conversion adds."""

    NOT_REPORTED = "not_reported"
    CONFLICT = "conflict"
    # Asked for in EUR, but no ECB rate covers the period. The reporting currency
    # has a value.
    NO_EXCHANGE_RATE = "no_exchange_rate"


class Company(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: CompanyId
    name: str
    filer_name: str | None = Field(description="Name as the company files it")
    ticker: str | None
    country: str | None = Field(description="ISO 3166 alpha-2")
    reporting_standard: str | None = Field(description="us-gaap or ifrs-full")
    fiscal_year_end: str | None = Field(description="MMDD")
    industry: str | None = Field(description="SIC description; null for EU companies")


class MetricValue(BaseModel):
    """One metric of one company and fiscal year, with the filing it comes from."""

    model_config = ConfigDict(frozen=True)

    metric: CanonicalMetric
    fiscal_year: int = Field(description="As the company names it")
    period_type: PeriodType
    period_start: date | None
    period_end: date
    value: Number | None = Field(description="Full units; null has a null_reason")
    currency: str | None = Field(description="ISO 4217 currency of value")
    null_reason: ValueNullReason | None
    is_revised: bool = Field(description="The value differs from the first reported")
    eur_rate: Number | None = Field(
        description="Units of the reporting currency per euro, for this period"
    )
    rate_basis: Literal["closing", "average", "none"] | None
    accession_number: str
    filed_date: date = Field(description="When the filing became public")
    filing_url: str | None


class FinancialValue(MetricValue):
    fact_id: str = Field(description="For /facts/{id}/lineage")
    form_type: str | None
    original_value: Number | None = Field(
        description="As first reported for its own year, in the same currency"
    )


class ComparedValue(MetricValue):
    company_id: CompanyId
    fact_id: str = Field(description="For /facts/{id}/lineage")


class ValueVersion(BaseModel):
    """A value as one filing reported it."""

    model_config = ConfigDict(frozen=True)

    fact_id: str = Field(description="For /facts/{id}/lineage")
    metric: CanonicalMetric
    fiscal_year: int
    period_end: date
    version: int = Field(description="Order of the filings that reported the period")
    value: Number | None
    currency: str | None
    null_reason: ValueNullReason | None
    value_changed: bool = Field(description="Differs from the last earlier value")
    is_own_year: bool = Field(
        description="The filing's own fiscal year; false for a comparative figure"
    )
    form_type: str | None
    is_amendment: bool
    accession_number: str
    filed_date: date
    filing_url: str | None


class History(BaseModel):
    company: Company
    versions: list[ValueVersion]


class CoverageStatus(StrEnum):
    """How a year's own annual report gave a metric."""

    REPORTED = "reported"
    # Computed from other reported values.
    DERIVED = "derived"
    NULL = "null"


class CoverageCell(BaseModel):
    """One company, metric and fiscal year of the coverage report."""

    model_config = ConfigDict(frozen=True)

    company_id: CompanyId
    metric: CanonicalMetric
    fiscal_year: int
    status: CoverageStatus
    null_reason: ValueNullReason | None
    filled_later: bool = Field(
        description="Null in its own report, but a later filing gave a value"
    )
    concept: str | None
    concept_changed: bool = Field(description="Another concept than the year before")
    mapping_confidence: str | None
    filing_url: str | None


class Metric(BaseModel):
    model_config = ConfigDict(frozen=True)

    metric: CanonicalMetric
    definition: str
    period_type: PeriodType
    role: str = Field(description="core, supporting or validation only")


class Financials(BaseModel):
    company: Company
    as_of: date | None = Field(description="Null: the latest values")
    values: list[FinancialValue]


class Comparison(BaseModel):
    companies: list[Company]
    values: list[ComparedValue]


class LineageValue(BaseModel):
    """The Gold row, as this filing reported it."""

    metric: CanonicalMetric
    fiscal_year: int
    period_start: date | None
    period_end: date
    value: Number | None
    currency: str | None
    null_reason: ValueNullReason | None
    version: int = Field(description="Order of the filings that reported the period")
    value_changed: bool = Field(description="Differs from the version before")


class LineageMapping(BaseModel):
    """How the concept was chosen."""

    mapping_id: str | None
    mapping_version: int
    confidence: str | None
    is_derived: bool
    derived_from: str | None = Field(
        description="For a derived value, the mapping rows it was computed from"
    )
    rationale: str | None = Field(description="Why the concept maps to the metric")


class LineageFact(BaseModel):
    """The reported fact in Silver."""

    fact_key: str
    taxonomy: str | None
    concept: str | None
    dimensions: str | None


class LineageFiling(BaseModel):
    accession_number: str
    form_type: str | None
    filed_date: date
    filed_date_source: str
    is_amendment: bool
    amends_accession: str | None
    url: str | None


class LineageFile(BaseModel):
    """The downloaded file in the landing volume."""

    path: str
    sha256: str | None
    ingest_run_id: str | None


class Lineage(BaseModel):
    """A value back to its source: value, mapping, fact, filing, file."""

    fact_id: str
    company: Company
    value: LineageValue
    mapping: LineageMapping
    fact: LineageFact | None = Field(
        description="Null for a derived value and for a null"
    )
    filing: LineageFiling
    file: LineageFile | None


class Health(BaseModel):
    status: Literal["ok", "unavailable"]
    warehouse: Literal["reachable", "unreachable"]


class ErrorResponse(BaseModel):
    detail: str
