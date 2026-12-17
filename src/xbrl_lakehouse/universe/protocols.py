from typing import Protocol

from xbrl_lakehouse.integrations.sec.schemas import SecDocument
from xbrl_lakehouse.integrations.sp500.schemas import IndexMember


class MemberList(Protocol):
    """Sp500Client provides it."""

    def members(self) -> list[IndexMember]: ...


class ConceptSource(Protocol):
    """SecClient provides it."""

    def get_company_concept(self, *, cik: int, concept: str) -> SecDocument: ...
