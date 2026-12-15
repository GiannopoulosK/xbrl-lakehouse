import json
from pathlib import Path
from typing import Any

import pytest

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "edgar"
CIKS = ["0000034088", "0000104169", "0000320193", "0000773840", "0001500435"]
MAX_BYTES = 500 * 1024  # pre-commit's check-added-large-files limit


def load(*, name: str) -> Any:
    return json.loads((FIXTURES / name).read_text())


def facts(*, cik: str, concept: str, taxonomy: str = "us-gaap") -> list[dict[str, Any]]:
    units = load(name=f"companyfacts_CIK{cik}.json")["facts"][taxonomy][concept][
        "units"
    ]
    return [fact for unit_facts in units.values() for fact in unit_facts]


def values_for(
    *, cik: str, concept: str, start: str, end: str
) -> dict[tuple[str, str], int]:
    """(form, accession) -> value for one period, across every filing that reports it."""
    return {
        (f["form"], f["accn"]): f["val"]
        for f in facts(cik=cik, concept=concept)
        if f.get("start") == start and f["end"] == end
    }


def test_fixtures_stay_under_the_size_limit() -> None:
    for path in FIXTURES.glob("*.json"):
        assert path.stat().st_size < MAX_BYTES, path.name


@pytest.mark.parametrize("cik", CIKS)
def test_every_accession_in_the_facts_is_a_listed_filing(cik: str) -> None:
    company_facts = load(name=f"companyfacts_CIK{cik}.json")["facts"]
    accessions = {
        f["accn"]
        for concepts in company_facts.values()
        for body in concepts.values()
        for unit_facts in body["units"].values()
        for f in unit_facts
    }
    listed = set(
        load(name=f"submissions_CIK{cik}.json")["filings"]["recent"]["accessionNumber"]
    )
    for history in FIXTURES.glob(f"submissions_history_CIK{cik}-*.json"):
        listed |= set(json.loads(history.read_text())["accessionNumber"])

    assert accessions <= listed


def test_walmart_needs_its_history_file() -> None:
    recent = set(
        load(name="submissions_CIK0000104169.json")["filings"]["recent"][
            "accessionNumber"
        ]
    )
    history = set(
        load(name="submissions_history_CIK0000104169-submissions-001.json")[
            "accessionNumber"
        ]
    )

    assert history and not history & recent


def test_honeywell_restated_fy2024_revenue_in_its_fy2025_10k() -> None:
    values = values_for(
        cik="0000773840",
        concept="RevenueFromContractWithCustomerExcludingAssessedTax",
        start="2024-01-01",
        end="2024-12-31",
    )

    assert set(values.values()) >= {38_498_000_000, 34_717_000_000}


def test_gopro_10ka_changed_fy2025_net_income() -> None:
    values = values_for(
        cik="0001500435", concept="NetIncomeLoss", start="2025-01-01", end="2025-12-31"
    )
    by_form = {form: value for (form, _), value in values.items()}

    assert by_form["10-K"] == -93_487_000
    assert by_form["10-K/A"] == -92_645_000


def test_exxon_reports_no_operating_income() -> None:
    company_facts = load(name="companyfacts_CIK0000034088.json")["facts"]["us-gaap"]

    assert "OperatingIncomeLoss" not in company_facts
    assert "Revenues" in company_facts


def test_walmart_fiscal_year_ends_in_january() -> None:
    assert load(name="submissions_CIK0000104169.json")["fiscalYearEnd"] == "0131"
    annual_ends = {
        f["end"]
        for f in facts(cik="0000104169", concept="Revenues")
        if f["form"] == "10-K" and f.get("start") == "2024-02-01"
    }

    assert annual_ends == {"2025-01-31"}


def test_apple_has_a_52_53_week_year() -> None:
    annual = {
        (f["start"], f["end"])
        for f in facts(
            cik="0000320193",
            concept="RevenueFromContractWithCustomerExcludingAssessedTax",
        )
        if f["form"] == "10-K" and f["fp"] == "FY" and f["end"] >= "2024-01-01"
    }
    ends = sorted({end for _, end in annual})

    # FY2024 and FY2025 end on different dates: the last Saturday of September.
    assert {"2024-09-28", "2025-09-27"} <= set(ends)


def test_balance_sheet_facts_are_instants() -> None:
    assets = facts(cik="0000320193", concept="Assets")

    assert assets and all("start" not in f for f in assets)


def test_a_10k_also_reports_quarters() -> None:
    # Honeywell's FY2025 10-K restates each 2024 quarter, so annual facts must be
    # told apart by period length, not by form.
    quarters = values_for(
        cik="0000773840",
        concept="RevenueFromContractWithCustomerExcludingAssessedTax",
        start="2024-01-01",
        end="2024-03-31",
    )

    assert any(form == "10-K" for form, _ in quarters)
