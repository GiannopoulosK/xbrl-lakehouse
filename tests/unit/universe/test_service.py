import json
from datetime import date
from pathlib import Path

import pytest

from xbrl_lakehouse.common.schemas import EdgarCompany, FiscalYearNaming, Universe
from xbrl_lakehouse.integrations.sec.errors import SecNotFoundError
from xbrl_lakehouse.integrations.sec.schemas import SecDocument
from xbrl_lakehouse.integrations.sp500.schemas import IndexMember
from xbrl_lakehouse.universe.schemas import Reason, Selection
from xbrl_lakehouse.universe.service import UniverseBuilder, UniverseFile

TODAY = date(2026, 12, 17)
EXXON = EdgarCompany(source="edgar", cik=34088, ticker="XOM", name="Exxon Mobil")
START, END = FiscalYearNaming.START, FiscalYearNaming.END
# (balance sheet date, fiscal year the 10-K states) of three 10-Ks.
DECEMBER = [("2023-12-31", 2023), ("2024-12-31", 2024), ("2025-12-31", 2025)]


def member(*, cik: int, ticker: str = "NEW", name: str = "New Corp") -> IndexMember:
    return IndexMember.model_validate({"Symbol": ticker, "Security": name, "CIK": cik})


class FakeSec:
    """Total assets in one 10-K per report, each with the year before too."""

    def __init__(
        self, *, reports: list[tuple[str, int]], form: str = "10-K", unit: str = "USD"
    ) -> None:
        self.asked: list[int] = []
        self._content = json.dumps(
            {
                "units": {
                    unit: [
                        {
                            "end": day.isoformat(),
                            "accn": f"a-{end}",
                            "fy": year,
                            "form": form,
                            "filed": end,
                            "val": 1,
                        }
                        for end, year in reports
                        for day in (
                            date.fromisoformat(end),
                            date.fromisoformat(end).replace(day=1, year=2000),
                        )
                    ]
                }
            }
        ).encode()

    def get_company_concept(self, *, cik: int, concept: str) -> SecDocument:
        self.asked.append(cik)
        if cik == 404:
            raise SecNotFoundError(message="gone")
        return SecDocument(url="u", content=self._content, last_modified=None)


class FakeList:
    def __init__(self, *members: IndexMember) -> None:
        self._members = list(members)

    def members(self) -> list[IndexMember]:
        return self._members


def select(*members: IndexMember, sec: FakeSec) -> Selection:
    return UniverseBuilder(
        members=FakeList(*members), concepts=sec, today=TODAY
    ).select(universe=Universe(fiscal_years=(2025,), companies=(EXXON,)))


@pytest.mark.parametrize(
    ("reports", "naming"),
    [
        (DECEMBER, END),
        # One filing's wrong year does not matter when both ways name it alike.
        ([*DECEMBER[:2], ("2025-12-31", 2024)], END),
        # Target, and Walmart with the same year end.
        ([("2024-02-03", 2023), ("2025-02-01", 2024), ("2026-01-31", 2025)], START),
        ([("2024-01-31", 2024), ("2025-01-31", 2025), ("2026-01-31", 2026)], END),
        # Seagate: one 10-K states a year that fits neither way.
        ([("2024-06-28", 2024), ("2025-06-27", 2027), ("2026-07-03", 2026)], END),
        # A 52/53-week year that ends in early January.
        ([("2025-12-28", 2025), ("2027-01-03", 2026)], END),
        # Only the last three count.
        ([("2022-01-31", 2021), *[(f"{y}-01-31", y) for y in (2024, 2025, 2026)]], END),
    ],
)
def test_the_last_reports_say_how_years_are_named(
    reports: list[tuple[str, int]], naming: FiscalYearNaming
) -> None:
    selection = select(member(cik=7), sec=FakeSec(reports=reports))

    assert selection.left_out == []
    assert [c.fiscal_year_named_by for c in selection.added] == [naming]


@pytest.mark.parametrize(
    ("cik", "sec", "reason"),
    [
        # CrowdStrike: two 10-Ks state the year before.
        (
            7,
            FakeSec(reports=[("2025-01-31", 2024), ("2026-01-31", 2026)]),
            Reason.UNCLEAR_NAMING,
        ),
        (7, FakeSec(reports=[("2026-01-31", 2030)]), Reason.UNCLEAR_NAMING),
        (404, FakeSec(reports=DECEMBER), Reason.NO_REPORT),
        (7, FakeSec(reports=DECEMBER[:1]), Reason.NO_REPORT),
        (7, FakeSec(reports=DECEMBER, form="10-Q"), Reason.NO_REPORT),
        (7, FakeSec(reports=DECEMBER, unit="EUR"), Reason.NO_REPORT),
    ],
)
def test_a_company_that_cannot_be_settled_is_left_out(
    cik: int, sec: FakeSec, reason: Reason
) -> None:
    selection = select(member(cik=cik), sec=sec)

    assert selection.added == []
    assert [(o.cik, o.reason) for o in selection.left_out] == [(cik, reason)]


def test_companies_in_the_universe_are_not_asked_about() -> None:
    sec = FakeSec(reports=DECEMBER)

    selection = select(
        member(cik=34088, ticker="XOM"), member(cik=2115436, ticker="XOM"), sec=sec
    )

    assert sec.asked == []
    assert selection.added == []
    # Exxon's new holding company has another CIK.
    assert [o.reason for o in selection.left_out] == [Reason.OTHER_CIK]


def test_added_entries_are_read_back_and_the_rest_is_kept(tmp_path: Path) -> None:
    text = (
        "fiscal_years = [2025] # a comment\n\n[[companies]]\n"
        'source = "edgar"\ncik = 34088\nticker = "XOM"\nname = "Exxon Mobil"\n'
    )
    new = [
        EdgarCompany(source="edgar", cik=1, ticker="BRK.B", name='Estée "X" \\ Co'),
        EdgarCompany(
            source="edgar", cik=2, ticker="T", name="T", fiscal_year_named_by=START
        ),
    ]

    extended = UniverseFile.extended(text=text, companies=new, today=TODAY)
    path = tmp_path / "universe.toml"
    path.write_text(extended, encoding="utf-8")

    assert extended.startswith(text)
    assert Universe.load(path=path).companies == (EXXON, *new)
    assert UniverseFile.extended(text=text, companies=[], today=TODAY) == text
