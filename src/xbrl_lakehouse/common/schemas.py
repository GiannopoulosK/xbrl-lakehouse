import tomllib
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, PositiveInt, field_validator

DEFAULT_UNIVERSE_PATH = Path("config/universe.toml")


class Source(StrEnum):
    """A filing source: the first part of a landed file's path (ADR 3)."""

    EDGAR = "edgar"
    ESEF = "esef"
    # Not a filing source: the euro reference rates, for the EUR comparison (ADR 15).
    ECB = "ecb"


class EdgarDataset(StrEnum):
    """The EDGAR documents the downloader fetches, as named in landed file names
    and the manifest's dataset column."""

    SUBMISSIONS = "submissions"
    # Older filings that do not fit in the submissions document.
    SUBMISSIONS_HISTORY = "submissions_history"
    COMPANYFACTS = "companyfacts"
    # A quarter of the SEC Financial Statement Data Sets: every filer's
    # filings of that quarter in one ZIP, fetched only where a company needs it.
    FSDS = "fsds"


class EsefDataset(StrEnum):
    """The filings.xbrl.org files the downloader fetches (ADR 13)."""

    # A yearly index file: every filing with a period end in that year.
    INDEX = "index"
    # One filing's facts, as filings.xbrl.org converts its report.
    XBRL_JSON = "xbrl_json"


class EcbDataset(StrEnum):
    """The ECB files the downloader fetches (ADR 15)."""

    # A calendar year of daily euro reference rates, every currency: the ECB's
    # EXR (exchange rates) dataset.
    EXR = "exr"


class FiscalYearNaming(StrEnum):
    """Which calendar year a company names its fiscal years after (ADR 17)."""

    # The year it ends in: Apple's year ending 2024-09-28 is fiscal 2024,
    # Walmart's ending 2025-01-31 fiscal 2025. Most companies.
    END = "end"
    # The year it starts in: Target's year ending 2025-02-01 is fiscal 2024.
    START = "start"


class CanonicalMetric(StrEnum):
    """The metrics every company is compared on (spec: Canonical metric mapping)."""

    REVENUE = "revenue"
    OPERATING_INCOME = "operating_income"
    NET_INCOME = "net_income"
    TOTAL_ASSETS = "total_assets"
    TOTAL_LIABILITIES = "total_liabilities"
    CASH = "cash"
    TOTAL_EQUITY = "total_equity"
    LIABILITIES_AND_EQUITY = "liabilities_and_equity"

    @property
    def period_type(self) -> "PeriodType":
        """Income statement metrics cover a period; balance sheet ones a date."""
        durations = {
            CanonicalMetric.REVENUE,
            CanonicalMetric.OPERATING_INCOME,
            CanonicalMetric.NET_INCOME,
        }
        return PeriodType.DURATION if self in durations else PeriodType.INSTANT


class PeriodType(StrEnum):
    INSTANT = "instant"
    DURATION = "duration"


class NullReason(StrEnum):
    """Why a metric value is null. Never zero instead."""

    NOT_REPORTED = "not_reported"
    CONFLICT = "conflict"


# A Financial Statement Data Sets quarter as the SEC names its file, e.g. 2025q1.
FsdsQuarter = Annotated[str, Field(pattern=r"^\d{4}q[1-4]$")]


class EdgarCompany(BaseModel):
    """A US company, filing with the SEC: identified by its CIK."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source: Literal["edgar"]
    cik: PositiveInt
    ticker: str
    name: str
    cases: tuple[str, ...] = ()
    note: str = ""
    # Financial Statement Data Sets quarters to fetch: those holding a filing
    # whose figures Company Facts leaves out (ADR 12).
    fsds_quarters: tuple[FsdsQuarter, ...] = ()
    fiscal_year_named_by: FiscalYearNaming = FiscalYearNaming.END


class EsefCompany(BaseModel):
    """An EU company, filing ESEF reports (filings.xbrl.org): identified by its
    LEI, the entity identifier of its filings."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source: Literal["esef"]
    lei: str = Field(pattern=r"^[A-Z0-9]{18}[0-9]{2}$")
    ticker: str
    name: str
    # Where the company is listed and reports, ISO 3166 alpha-2.
    country: str = Field(pattern=r"^[A-Z]{2}$")
    # Last day of its financial year, MM-DD: filings for other period ends are
    # interim reports, which are not downloaded (ADR 13).
    fiscal_year_end: str = Field(pattern=r"^(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$")
    fiscal_year_named_by: FiscalYearNaming = FiscalYearNaming.END
    cases: tuple[str, ...] = ()
    note: str = ""


Company = Annotated[EdgarCompany | EsefCompany, Field(discriminator="source")]


class Universe(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    # The years the slice is validated on (hand checks, coverage). Declarative:
    # downloads are per company and hold every year, so nothing filters on it.
    fiscal_years: tuple[int, ...] = Field(min_length=1)
    companies: tuple[Company, ...] = Field(min_length=1)

    @field_validator("fiscal_years")
    @classmethod
    def _unique_years(cls, years: tuple[int, ...]) -> tuple[int, ...]:
        if len(set(years)) != len(years):
            raise ValueError("fiscal_years contains duplicates")
        return years

    @field_validator("companies")
    @classmethod
    def _unique_ids(cls, companies: tuple[Company, ...]) -> tuple[Company, ...]:
        ciks = [str(c.cik) for c in companies if isinstance(c, EdgarCompany)]
        leis = [c.lei for c in companies if isinstance(c, EsefCompany)]
        for kind, ids in (("CIKs", ciks), ("LEIs", leis)):
            duplicates = sorted({i for i in ids if ids.count(i) > 1})
            if duplicates:
                raise ValueError(f"duplicate {kind}: {duplicates}")
        return companies

    @classmethod
    def load(cls, *, path: Path = DEFAULT_UNIVERSE_PATH) -> "Universe":
        with path.open("rb") as f:
            return cls.model_validate(tomllib.load(f))

    @property
    def edgar_companies(self) -> tuple[EdgarCompany, ...]:
        return tuple(c for c in self.companies if isinstance(c, EdgarCompany))

    @property
    def esef_companies(self) -> tuple[EsefCompany, ...]:
        return tuple(c for c in self.companies if isinstance(c, EsefCompany))
