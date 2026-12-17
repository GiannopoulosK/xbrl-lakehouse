from pathlib import Path

import pytest
from pydantic import ValidationError

from xbrl_lakehouse.common.schemas import (
    DEFAULT_UNIVERSE_PATH,
    FiscalYearNaming,
    Universe,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
SLICE_PATH = REPO_ROOT / "tests" / "fixtures" / "universe.toml"

COMPANY = """
[[companies]]
source = "edgar"
cik = {cik}
ticker = "T{cik}"
name = "Company {cik}"
"""

ESEF_COMPANY = """
[[companies]]
source = "esef"
lei = "{lei}"
ticker = "E"
name = "Company {lei}"
country = "NL"
fiscal_year_end = "12-31"
"""


def write_universe(*, tmp_path: Path, body: str) -> Path:
    path = tmp_path / "universe.toml"
    path.write_text(body)
    return path


def test_the_slice_covers_the_slice_requirements() -> None:
    universe = Universe.load(path=SLICE_PATH)

    assert universe.fiscal_years == (2024, 2025)
    assert len(universe.edgar_companies) == 5
    assert len(universe.esef_companies) == 5
    cases = {case for company in universe.companies for case in company.cases}
    # Phase 1 step 1: the US slice must include each of these situations.
    assert "non_december_year_end" in cases
    assert "non_controlling_interests" in cases
    assert {"amended_filing", "revised_comparatives"} & cases
    # Phase 2 step 1: and the EU slice these.
    eu_cases = {case for company in universe.esef_companies for case in company.cases}
    assert {"missing_operating_income", "non_eur_currency"} <= eu_cases


def test_the_universe_is_the_sp500_and_twenty_eu_companies_from_fy2019() -> None:
    universe = Universe.load(path=REPO_ROOT / DEFAULT_UNIVERSE_PATH)

    assert universe.fiscal_years == tuple(range(2019, 2026))
    # 500 companies, less the new ones with no annual report yet, and GoPro.
    assert 490 <= len(universe.edgar_companies) <= 520
    assert len(universe.esef_companies) == 20


def test_every_slice_company_is_in_the_universe_unchanged() -> None:
    """The fixtures are of the slice; the pipeline runs on the universe."""
    universe = Universe.load(path=REPO_ROOT / DEFAULT_UNIVERSE_PATH)

    for company in Universe.load(path=SLICE_PATH).companies:
        assert company in universe.companies, company.ticker


def test_loads_a_minimal_universe(tmp_path: Path) -> None:
    path = write_universe(
        tmp_path=tmp_path, body="fiscal_years = [2025]\n" + COMPANY.format(cik=1)
    )

    universe = Universe.load(path=path)

    assert universe.edgar_companies[0].cik == 1
    assert universe.edgar_companies[0].cases == ()
    assert universe.esef_companies == ()


def test_loads_an_esef_company_by_its_lei(tmp_path: Path) -> None:
    lei = "724500K5PTPSST86UQ23"
    body = (
        "fiscal_years = [2025]\n" + COMPANY.format(cik=1) + ESEF_COMPANY.format(lei=lei)
    )

    universe = Universe.load(path=write_universe(tmp_path=tmp_path, body=body))

    assert [c.lei for c in universe.esef_companies] == [lei]
    assert [c.cik for c in universe.edgar_companies] == [1]


@pytest.mark.parametrize(
    ("lei", "error"),
    [("724500K5PTPSST86UQ2", "lei"), ("724500k5ptpsst86uq23", "lei")],
)
def test_rejects_a_malformed_lei(tmp_path: Path, lei: str, error: str) -> None:
    body = "fiscal_years = [2025]\n" + ESEF_COMPANY.format(lei=lei)

    with pytest.raises(ValidationError, match=error):
        Universe.load(path=write_universe(tmp_path=tmp_path, body=body))


def test_rejects_duplicate_leis(tmp_path: Path) -> None:
    company = ESEF_COMPANY.format(lei="724500K5PTPSST86UQ23")
    body = "fiscal_years = [2025]\n" + company + company

    with pytest.raises(ValidationError, match="duplicate LEIs"):
        Universe.load(path=write_universe(tmp_path=tmp_path, body=body))


def test_rejects_duplicate_ciks(tmp_path: Path) -> None:
    body = "fiscal_years = [2025]\n" + COMPANY.format(cik=7) + COMPANY.format(cik=7)

    with pytest.raises(ValidationError, match="duplicate CIKs"):
        Universe.load(path=write_universe(tmp_path=tmp_path, body=body))


def test_rejects_unknown_fields(tmp_path: Path) -> None:
    body = "fiscal_years = [2025]\n" + COMPANY.format(cik=1) + 'sector = "tech"\n'

    with pytest.raises(ValidationError, match="sector"):
        Universe.load(path=write_universe(tmp_path=tmp_path, body=body))


def test_rejects_an_empty_year_list(tmp_path: Path) -> None:
    body = "fiscal_years = []\n" + COMPANY.format(cik=1)

    with pytest.raises(ValidationError, match="fiscal_years"):
        Universe.load(path=write_universe(tmp_path=tmp_path, body=body))


def test_data_sets_quarters_are_named_as_the_sec_names_them(tmp_path: Path) -> None:
    good = (
        "fiscal_years = [2025]\n"
        + COMPANY.format(cik=1)
        + 'fsds_quarters = ["2025q1"]\n'
    )
    bad = good.replace("2025q1", "2025-Q1")

    universe = Universe.load(path=write_universe(tmp_path=tmp_path, body=good))
    assert universe.edgar_companies[0].fsds_quarters == ("2025q1",)
    with pytest.raises(ValidationError, match="fsds_quarters"):
        Universe.load(path=write_universe(tmp_path=tmp_path, body=bad))


def test_fiscal_years_are_named_after_their_end_unless_stated(tmp_path: Path) -> None:
    body = (
        "fiscal_years = [2025]\n"
        + COMPANY.format(cik=1)
        + COMPANY.format(cik=2)
        + 'fiscal_year_named_by = "start"\n'
    )

    first, second = Universe.load(
        path=write_universe(tmp_path=tmp_path, body=body)
    ).edgar_companies

    assert first.fiscal_year_named_by == FiscalYearNaming.END
    assert second.fiscal_year_named_by == FiscalYearNaming.START


def test_rejects_an_unknown_fiscal_year_naming(tmp_path: Path) -> None:
    body = (
        "fiscal_years = [2025]\n"
        + COMPANY.format(cik=1)
        + 'fiscal_year_named_by = "middle"\n'
    )

    with pytest.raises(ValidationError, match="fiscal_year_named_by"):
        Universe.load(path=write_universe(tmp_path=tmp_path, body=body))
