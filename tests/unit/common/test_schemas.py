from pathlib import Path

import pytest
from pydantic import ValidationError

from xbrl_lakehouse.common.schemas import DEFAULT_UNIVERSE_PATH, Universe

REPO_ROOT = Path(__file__).resolve().parents[3]

COMPANY = """
[[companies]]
source = "edgar"
cik = {cik}
ticker = "T{cik}"
name = "Company {cik}"
"""


def write_universe(*, tmp_path: Path, body: str) -> Path:
    path = tmp_path / "universe.toml"
    path.write_text(body)
    return path


def test_repository_universe_covers_the_slice_requirements() -> None:
    universe = Universe.load(path=REPO_ROOT / DEFAULT_UNIVERSE_PATH)

    assert universe.fiscal_years == (2024, 2025)
    assert len(universe.companies_for(source="edgar")) == 5
    cases = {case for company in universe.companies for case in company.cases}
    # Phase 1 step 1: the US slice must include each of these situations.
    assert "non_december_year_end" in cases
    assert "non_controlling_interests" in cases
    assert {"amended_filing", "revised_comparatives"} & cases


def test_loads_a_minimal_universe(tmp_path: Path) -> None:
    path = write_universe(
        tmp_path=tmp_path, body="fiscal_years = [2025]\n" + COMPANY.format(cik=1)
    )

    universe = Universe.load(path=path)

    assert universe.companies[0].cik == 1
    assert universe.companies[0].cases == ()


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

    assert Universe.load(path=write_universe(tmp_path=tmp_path, body=good)).companies[
        0
    ].fsds_quarters == ("2025q1",)
    with pytest.raises(ValidationError, match="fsds_quarters"):
        Universe.load(path=write_universe(tmp_path=tmp_path, body=bad))
