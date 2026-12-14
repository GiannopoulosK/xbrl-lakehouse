from pathlib import Path

import pytest
from pydantic import ValidationError

from xbrl_lakehouse.common.config import DEFAULT_UNIVERSE_PATH, load_universe

REPO_ROOT = Path(__file__).resolve().parents[3]

COMPANY = """
[[companies]]
source = "edgar"
cik = {cik}
ticker = "T{cik}"
name = "Company {cik}"
"""


def write_universe(tmp_path: Path, body: str) -> Path:
    path = tmp_path / "universe.toml"
    path.write_text(body)
    return path


def test_repository_universe_covers_the_slice_requirements() -> None:
    universe = load_universe(REPO_ROOT / DEFAULT_UNIVERSE_PATH)

    assert universe.fiscal_years == (2024, 2025)
    assert len(universe.companies_for("edgar")) == 5
    cases = {case for company in universe.companies for case in company.cases}
    # Phase 1 step 1: the US slice must include each of these situations.
    assert "non_december_year_end" in cases
    assert "non_controlling_interests" in cases
    assert {"amended_filing", "revised_comparatives"} & cases


def test_loads_a_minimal_universe(tmp_path: Path) -> None:
    path = write_universe(tmp_path, "fiscal_years = [2025]\n" + COMPANY.format(cik=1))

    universe = load_universe(path)

    assert universe.companies[0].cik == 1
    assert universe.companies[0].cases == ()


def test_rejects_duplicate_ciks(tmp_path: Path) -> None:
    body = "fiscal_years = [2025]\n" + COMPANY.format(cik=7) + COMPANY.format(cik=7)

    with pytest.raises(ValidationError, match="duplicate CIKs"):
        load_universe(write_universe(tmp_path, body))


def test_rejects_unknown_fields(tmp_path: Path) -> None:
    body = "fiscal_years = [2025]\n" + COMPANY.format(cik=1) + 'sector = "tech"\n'

    with pytest.raises(ValidationError, match="sector"):
        load_universe(write_universe(tmp_path, body))


def test_rejects_an_empty_year_list(tmp_path: Path) -> None:
    body = "fiscal_years = []\n" + COMPANY.format(cik=1)

    with pytest.raises(ValidationError, match="fiscal_years"):
        load_universe(write_universe(tmp_path, body))
