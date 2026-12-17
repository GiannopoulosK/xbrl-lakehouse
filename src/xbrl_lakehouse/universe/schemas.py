from enum import StrEnum

from pydantic import BaseModel, ConfigDict, PositiveInt

from xbrl_lakehouse.common.schemas import EdgarCompany, FiscalYearNaming


class AnnualReport(BaseModel):
    """What an annual report says of its own year."""

    model_config = ConfigDict(frozen=True)

    # The calendar years the two ways of naming give its fiscal year (ADR 17).
    named_by_end: int
    named_by_start: int
    stated: int | None

    @property
    def naming(self) -> FiscalYearNaming | None:
        """What the stated year says, or None if it fits neither. A year for which
        both ways give the same name, as for a December year end, says END."""
        if self.named_by_end in (self.named_by_start, self.stated):
            return FiscalYearNaming.END
        return FiscalYearNaming.START if self.stated == self.named_by_start else None


class Reason(StrEnum):
    """Why a member of the index was not added."""

    OTHER_CIK = "its ticker is in the universe under another CIK"
    NO_REPORT = "no recent 10-K with total assets in US dollars"
    UNCLEAR_NAMING = "its 10-Ks disagree on how it names its fiscal years"


class LeftOut(BaseModel):
    model_config = ConfigDict(frozen=True)

    cik: PositiveInt
    ticker: str
    name: str
    reason: Reason


class Selection(BaseModel):
    added: list[EdgarCompany]
    left_out: list[LeftOut]
