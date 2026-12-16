import json

import pytest

from xbrl_lakehouse.integrations.xbrl_filings.errors import XbrlFilingsResponseError
from xbrl_lakehouse.integrations.xbrl_filings.schemas import XbrlFilingsDocument
from xbrl_lakehouse.integrations.xbrl_filings.service import XbrlFilingsService

KONE = "2138001CNF45JP5XZK38"


def document(*, content: object) -> XbrlFilingsDocument:
    return XbrlFilingsDocument(
        url="https://x.test/file.json",
        content=json.dumps(content).encode(),
        last_modified=None,
    )


def index_entry(*, fxo_id: str, entity: str, **attributes: object) -> object:
    return {
        "type": "filing",
        "id": "1",
        "attributes": {
            "fxo_id": fxo_id,
            "period_end": "2025-12-31",
            "country": "FI",
            **attributes,
        },
        "relationships": {"entity": {"data": {"type": "entity", "id": entity}}},
    }


def test_index_filings_carry_their_entitys_lei() -> None:
    index = {
        "data": [
            index_entry(
                fxo_id=f"{KONE}-2025-12-31-ESEF-FI-0",
                entity="7",
                published="2026-02-03 10:00:00",
                error_count=2,
                json_url="/kone.json",
                viewer_url="/viewer.html",
            ),
            # An entity the file does not include is left out.
            index_entry(fxo_id=f"{KONE}-2025-12-31-ESEF-FI-1", entity="8"),
        ],
        "included": [{"type": "entity", "id": "7", "attributes": {"identifier": KONE}}],
        "meta": {"count": 2},
    }

    [filing] = XbrlFilingsService.index_filings(
        document=document(content=index), leis={KONE}
    )

    assert filing.filing_id == f"{KONE}-2025-12-31-ESEF-FI-0"
    assert filing.lei == KONE
    assert filing.period_end.isoformat() == "2025-12-31"
    assert filing.published == "2026-02-03 10:00:00"
    assert filing.error_count == 2
    assert filing.json_url == "/kone.json"


def test_an_index_that_is_not_one_is_a_response_error() -> None:
    with pytest.raises(XbrlFilingsResponseError, match="not an index file"):
        XbrlFilingsService.index_filings(
            document=document(content={"errors": []}), leis={KONE}
        )


def test_a_malformed_filing_of_an_entity_asked_for_is_a_response_error() -> None:
    index = {
        "data": [index_entry(fxo_id="LEI-2025-12-31-ESEF-FI-0", entity="7")],
        "included": [{"type": "entity", "id": "7", "attributes": {"identifier": KONE}}],
    }

    with pytest.raises(XbrlFilingsResponseError, match="malformed filing"):
        XbrlFilingsService.index_filings(document=document(content=index), leis={KONE})


def fact(*, language: str | None = None) -> object:
    dimensions = {"concept": "ifrs-full:Revenue"}
    if language:
        dimensions["language"] = language
    return {"value": "1", "dimensions": dimensions}


def test_report_language_is_the_most_common_one_of_the_text_facts() -> None:
    report = {
        "facts": {
            "a": fact(language="FI"),
            "b": fact(language="en"),
            "c": fact(language="en-GB"),
            "d": fact(language="EN"),
            "e": fact(),
        }
    }

    assert XbrlFilingsService.report_language(document=document(content=report)) == (
        "en"
    )


def test_a_report_without_text_facts_has_no_language() -> None:
    report = {"facts": {"a": fact()}}

    assert XbrlFilingsService.report_language(document=document(content=report)) is None


def test_a_report_that_is_not_xbrl_json_is_a_response_error() -> None:
    with pytest.raises(XbrlFilingsResponseError, match="not an xBRL-JSON report"):
        XbrlFilingsService.report_language(document=document(content=[1, 2]))


@pytest.mark.parametrize(
    ("language", "english"),
    [("en", True), ("en-gb", True), ("fi", False), ("eng", False), (None, False)],
)
def test_is_english(language: str | None, english: bool) -> None:
    assert XbrlFilingsService.is_english(language=language) is english
