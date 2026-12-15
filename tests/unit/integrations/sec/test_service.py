import json

import pytest

from xbrl_lakehouse.integrations.sec.errors import SecResponseError
from xbrl_lakehouse.integrations.sec.schemas import SecDocument
from xbrl_lakehouse.integrations.sec.service import SecService


def document(*, content: object) -> SecDocument:
    return SecDocument(
        url="https://data.sec.gov/submissions/CIK0000104169.json",
        content=json.dumps(content).encode(),
        last_modified=None,
    )


def history_entry(*, name: str) -> dict[str, object]:
    return {
        "name": name,
        "filingCount": 2001,
        "filingFrom": "2012-12-21",
        "filingTo": "2023-06-28",
    }


def test_format_cik_pads_to_ten_digits() -> None:
    assert SecService.format_cik(cik=320193) == "0000320193"


@pytest.mark.parametrize("cik", [0, -1, 10**10])
def test_format_cik_rejects_invalid_values(cik: int) -> None:
    with pytest.raises(ValueError):
        SecService.format_cik(cik=cik)


def test_lists_history_file_names_in_order() -> None:
    names = ["CIK0000104169-submissions-001.json", "CIK0000104169-submissions-002.json"]
    content = {
        "cik": "0000104169",
        "name": "Walmart Inc.",
        "filings": {"recent": {}, "files": [history_entry(name=n) for n in names]},
    }

    assert (
        SecService.submissions_history_files(document=document(content=content))
        == names
    )


def test_no_history_files() -> None:
    content = {"cik": "0001500435", "filings": {"recent": {}, "files": []}}

    assert (
        SecService.submissions_history_files(document=document(content=content)) == []
    )


@pytest.mark.parametrize(
    "content",
    [
        {"filings": {"files": []}},
        {"cik": "1", "filings": {"files": [history_entry(name="../../etc/passwd")]}},
        ["not", "an", "object"],
    ],
)
def test_rejects_unexpected_shapes_and_names(content: object) -> None:
    with pytest.raises(SecResponseError):
        SecService.submissions_history_files(document=document(content=content))


def test_rejects_a_body_that_is_not_json() -> None:
    html = SecDocument(url="u", content=b"<html>maintenance</html>", last_modified=None)

    with pytest.raises(SecResponseError):
        SecService.submissions_history_files(document=html)
