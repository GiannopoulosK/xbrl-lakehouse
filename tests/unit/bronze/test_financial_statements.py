import hashlib
import io
import shutil
import zipfile
from datetime import date
from pathlib import Path

from xbrl_lakehouse.bronze.financial_statements import FinancialStatementsLoader

FIXTURE = Path(__file__).resolve().parents[2] / "fixtures" / "edgar" / "fsds_2025q1.zip"
EXXON = 34088
EXXON_10K = "0000034088-25-000010"


def fixture_lines(*, ciks: set[int]) -> list[tuple[str, int, str | None]]:
    with zipfile.ZipFile(FIXTURE) as archive:
        return list(FinancialStatementsLoader.lines(archive=archive, ciks=ciks))


def test_keeps_each_header_and_only_the_lines_of_the_companies() -> None:
    lines = fixture_lines(ciks={EXXON})

    headers = [(member, line) for member, number, line in lines if number == 1]
    assert [member for member, _ in headers] == list(FinancialStatementsLoader.MEMBERS)
    assert headers[0][1] is not None and headers[0][1].startswith("adsh\tcik\tname")
    body = [line or "" for _, number, line in lines if number > 1]
    # The fixture also holds three other filers' submissions.
    assert body and all(EXXON_10K in line for line in body)
    members = {member for member, number, _ in lines if number > 1}
    assert members == set(FinancialStatementsLoader.MEMBERS)


def test_keeps_only_the_custom_tags_of_those_submissions() -> None:
    tags = [
        line
        for member, n, line in fixture_lines(ciks={EXXON})
        if member == "tag.txt" and n > 1
    ]

    assert tags
    assert all((line or "").split("\t")[1] == EXXON_10K for line in tags)


def test_line_numbers_point_into_the_original_file() -> None:
    lines = fixture_lines(ciks={EXXON})
    with zipfile.ZipFile(FIXTURE) as archive:
        num = archive.read("num.txt").decode().split("\n")

    for member, number, line in lines:
        if member == "num.txt":
            assert num[number - 1] == line


def test_no_company_keeps_only_the_headers() -> None:
    assert [n for _, n, _ in fixture_lines(ciks=set())] == [1, 1, 1, 1]


def test_rows_take_quarter_run_and_date_from_the_landing_path(tmp_path: Path) -> None:
    landed = tmp_path / "edgar" / "2026-12-16" / "run-1" / "fsds_2025q1.zip"
    landed.parent.mkdir(parents=True)
    shutil.copy(FIXTURE, landed)

    rows = FinancialStatementsLoader.rows(path=str(landed), ciks={EXXON})

    path, quarter, ingest_date, run_id, sha256, member, number, line = rows[0]
    assert (path, quarter, ingest_date, run_id) == (
        str(landed),
        "2025q1",
        date(2026, 12, 16),
        "run-1",
    )
    assert sha256 == hashlib.sha256(FIXTURE.read_bytes()).hexdigest()
    assert (member, number) == ("sub.txt", 1)


def test_a_path_outside_the_layout_keeps_its_rows_with_null_parts(
    tmp_path: Path,
) -> None:
    stray = tmp_path / "2025q1.zip"
    shutil.copy(FIXTURE, stray)

    rows = FinancialStatementsLoader.rows(path=str(stray), ciks={EXXON})

    assert rows and {(r[1], r[2], r[3]) for r in rows} == {(None, None, None)}


def test_a_line_that_is_not_utf8_is_kept_as_null() -> None:
    content = io.BytesIO()
    with zipfile.ZipFile(content, "w") as archive:
        archive.writestr("sub.txt", b"adsh\tcik\tname\nA-1\t7\tCaf\xe9\n")
        archive.writestr("num.txt", b"adsh\ttag\nA-1\tRevenues\n")
        archive.writestr("pre.txt", b"adsh\treport\n")
        archive.writestr("tag.txt", b"tag\tversion\n")

    with zipfile.ZipFile(content) as archive:
        lines = list(FinancialStatementsLoader.lines(archive=archive, ciks={7}))

    assert lines == [
        ("sub.txt", 1, "adsh\tcik\tname"),
        ("sub.txt", 2, None),
        ("num.txt", 1, "adsh\ttag"),
        ("num.txt", 2, "A-1\tRevenues"),
        ("pre.txt", 1, "adsh\treport"),
        ("tag.txt", 1, "tag\tversion"),
    ]
