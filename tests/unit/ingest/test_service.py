import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from xbrl_lakehouse.common.schemas import Company
from xbrl_lakehouse.ingest.schemas import FileStatus, IngestRun, ManifestRecord
from xbrl_lakehouse.ingest.service import EdgarIngestionService
from xbrl_lakehouse.ingest.storage import LocalStorage
from xbrl_lakehouse.integrations.sec.errors import (
    SecAccessDeniedError,
    SecError,
    SecNotFoundError,
)
from xbrl_lakehouse.integrations.sec.schemas import SecDocument

APPLE = Company(source="edgar", cik=320193, ticker="AAPL", name="Apple Inc.")
WALMART = Company(source="edgar", cik=104169, ticker="WMT", name="Walmart Inc.")
FETCHED_AT = datetime(2026, 12, 14, 9, 0, tzinfo=UTC)
WMT_HISTORY = "CIK0000104169-submissions-001.json"


def submissions(cik: int, *history: str, note: str = "") -> bytes:
    files = [
        {
            "name": name,
            "filingCount": 10,
            "filingFrom": "2012-01-01",
            "filingTo": "2023-06-28",
        }
        for name in history
    ]
    document = {
        "cik": f"{cik:010d}",
        "note": note,
        "filings": {"recent": {}, "files": files},
    }
    return json.dumps(document).encode()


class FakeSec:
    """Serves documents by key: ("submissions", cik), ("companyfacts", cik) or a
    history file name. A value that is an exception is raised instead."""

    def __init__(self, documents: dict[object, bytes | SecError]) -> None:
        self.documents = documents
        self.requests: list[object] = []

    def get_submissions(self, cik: int) -> SecDocument:
        return self._get(("submissions", cik), f"https://sec.test/submissions/{cik}")

    def get_submissions_file(self, name: str) -> SecDocument:
        return self._get(name, f"https://sec.test/submissions/{name}")

    def get_company_facts(self, cik: int) -> SecDocument:
        return self._get(("companyfacts", cik), f"https://sec.test/companyfacts/{cik}")

    def _get(self, key: object, url: str) -> SecDocument:
        self.requests.append(key)
        value = self.documents[key]
        if isinstance(value, SecError):
            raise value
        return SecDocument(url=url, content=value, last_modified=None)


def apple_sec() -> FakeSec:
    return FakeSec(
        {
            ("submissions", 320193): submissions(320193),
            ("companyfacts", 320193): b"facts",
        }
    )


def run_at(hour: int, suffix: str) -> IngestRun:
    return IngestRun(
        run_id=f"run-{suffix}", started_at=datetime(2026, 12, 14, hour, tzinfo=UTC)
    )


def read_manifest(storage: LocalStorage, run: IngestRun) -> list[ManifestRecord]:
    lines = storage.read(EdgarIngestionService.manifest_path(run)).decode().splitlines()
    return [ManifestRecord.model_validate_json(line) for line in lines]


@pytest.fixture
def storage(tmp_path: Path) -> LocalStorage:
    return LocalStorage(tmp_path)


def test_run_id_is_sortable_and_unique() -> None:
    now = datetime(2026, 12, 14, 9, 30, 5, tzinfo=UTC)

    first, second = IngestRun.start(now), IngestRun.start(now)

    assert first.run_id.startswith("20261214T093005Z-")
    assert first.run_id != second.run_id
    assert first.ingest_date == "2026-12-14"


def test_first_run_uploads_every_file_and_writes_the_manifest(
    storage: LocalStorage,
) -> None:
    run = run_at(9, "a")

    service = EdgarIngestionService(apple_sec(), storage, run, clock=lambda: FETCHED_AT)

    result = service.ingest([APPLE])

    assert storage.list_files("edgar") == [
        "edgar/2026-12-14/run-a/companyfacts_CIK0000320193.json",
        "edgar/2026-12-14/run-a/submissions_CIK0000320193.json",
    ]
    assert (
        storage.read("edgar/2026-12-14/run-a/companyfacts_CIK0000320193.json")
        == b"facts"
    )
    assert result.count(FileStatus.UPLOADED) == 2
    assert result.failures == []
    assert result.manifest_location == storage.location(
        "manifests/2026-12-14/run-a.jsonl"
    )

    facts = read_manifest(storage, run)[1]
    assert facts.dataset == "companyfacts"
    assert facts.entity_id == "0000320193"
    assert facts.sha256 == hashlib.sha256(b"facts").hexdigest()
    assert facts.size_bytes == 5
    assert facts.path == storage.location(
        "edgar/2026-12-14/run-a/companyfacts_CIK0000320193.json"
    )
    assert facts.source_url == "https://sec.test/companyfacts/320193"
    assert facts.fetched_at == FETCHED_AT


def test_history_files_are_downloaded_after_the_submissions(
    storage: LocalStorage,
) -> None:
    sec = FakeSec(
        {
            ("submissions", 104169): submissions(104169, WMT_HISTORY),
            WMT_HISTORY: b"older filings",
            ("companyfacts", 104169): b"facts",
        }
    )
    run = run_at(9, "a")

    EdgarIngestionService(sec, storage, run).ingest([WALMART])

    assert sec.requests == [
        ("submissions", 104169),
        WMT_HISTORY,
        ("companyfacts", 104169),
    ]
    assert (
        storage.read(f"edgar/2026-12-14/run-a/submissions_history_{WMT_HISTORY}")
        == b"older filings"
    )
    history = read_manifest(storage, run)[1]
    assert history.dataset == "submissions_history"
    assert history.entity_id == "0000104169"
    assert history.source_url == f"https://sec.test/submissions/{WMT_HISTORY}"


def test_unchanged_files_are_recorded_but_not_uploaded_again(
    storage: LocalStorage,
) -> None:
    sec = FakeSec(
        {
            ("submissions", 104169): submissions(104169, WMT_HISTORY),
            WMT_HISTORY: b"older filings",
            ("companyfacts", 104169): b"facts",
        }
    )
    EdgarIngestionService(sec, storage, run_at(9, "a")).ingest([WALMART])

    sec.documents[("submissions", 104169)] = submissions(
        104169, WMT_HISTORY, note="new 8-K"
    )
    second = run_at(10, "b")
    result = EdgarIngestionService(sec, storage, second).ingest([WALMART])

    assert storage.list_files("edgar/2026-12-14/run-b") == [
        "edgar/2026-12-14/run-b/submissions_CIK0000104169.json"
    ]
    statuses = {r.dataset: r.status for r in read_manifest(storage, second)}
    assert statuses == {
        "submissions": FileStatus.UPLOADED,
        "submissions_history": FileStatus.UNCHANGED,
        "companyfacts": FileStatus.UNCHANGED,
    }
    assert result.records[2].path is None


def test_a_file_that_changes_back_is_uploaded_again(storage: LocalStorage) -> None:
    sec = apple_sec()
    EdgarIngestionService(sec, storage, run_at(8, "a")).ingest([APPLE])
    sec.documents[("companyfacts", 320193)] = b"v2"
    EdgarIngestionService(sec, storage, run_at(9, "b")).ingest([APPLE])
    sec.documents[("companyfacts", 320193)] = b"facts"

    result = EdgarIngestionService(sec, storage, run_at(10, "c")).ingest([APPLE])

    assert result.records[1].status is FileStatus.UPLOADED


def test_a_failed_file_does_not_stop_the_run(storage: LocalStorage) -> None:
    sec = FakeSec(
        {
            ("submissions", 320193): submissions(320193),
            ("companyfacts", 320193): SecNotFoundError("no XBRL data"),
            ("submissions", 104169): submissions(104169),
            ("companyfacts", 104169): b"wmt facts",
        }
    )

    result = EdgarIngestionService(sec, storage, run_at(9, "a")).ingest(
        [APPLE, WALMART]
    )

    assert result.failures == ["AAPL companyfacts: no XBRL data"]
    assert result.count(FileStatus.UPLOADED) == 3


def test_failed_submissions_skip_history_but_not_company_facts(
    storage: LocalStorage,
) -> None:
    sec = FakeSec(
        {
            ("submissions", 104169): SecNotFoundError("gone"),
            ("companyfacts", 104169): b"facts",
        }
    )

    result = EdgarIngestionService(sec, storage, run_at(9, "a")).ingest([WALMART])

    assert sec.requests == [("submissions", 104169), ("companyfacts", 104169)]
    assert result.failures == ["WMT submissions: gone"]


def test_unreadable_submissions_are_kept_and_reported(storage: LocalStorage) -> None:
    sec = FakeSec(
        {
            ("submissions", 104169): b"<html>maintenance</html>",
            ("companyfacts", 104169): b"facts",
        }
    )

    result = EdgarIngestionService(sec, storage, run_at(9, "a")).ingest([WALMART])

    assert result.count(FileStatus.UPLOADED) == 2
    assert len(result.failures) == 1
    assert result.failures[0].startswith("WMT submissions_history: ")


def test_access_denied_stops_the_run_but_keeps_the_manifest(
    storage: LocalStorage,
) -> None:
    sec = FakeSec(
        {
            ("submissions", 320193): submissions(320193),
            ("companyfacts", 320193): SecAccessDeniedError("403"),
            ("submissions", 104169): submissions(104169),
        }
    )
    run = run_at(9, "a")

    with pytest.raises(SecAccessDeniedError):
        EdgarIngestionService(sec, storage, run).ingest([APPLE, WALMART])

    assert [r.dataset for r in read_manifest(storage, run)] == ["submissions"]


def test_no_manifest_when_nothing_was_fetched(storage: LocalStorage) -> None:
    sec = FakeSec(
        {
            ("submissions", 320193): SecNotFoundError("gone"),
            ("companyfacts", 320193): SecNotFoundError("gone"),
        }
    )

    result = EdgarIngestionService(sec, storage, run_at(9, "a")).ingest([APPLE])

    assert result.manifest_location is None
    assert storage.list_files("manifests") == []


def test_latest_hash_is_the_most_recent_upload_per_url(storage: LocalStorage) -> None:
    def record(url: str, sha: str, hour: int, status: FileStatus) -> str:
        return ManifestRecord(
            ingest_run_id="r",
            source="edgar",
            dataset="companyfacts",
            entity_id="0000320193",
            source_url=url,
            path=None,
            sha256=sha,
            size_bytes=1,
            last_modified=None,
            fetched_at=datetime(2026, 12, 14, hour, tzinfo=UTC),
            status=status,
        ).model_dump_json()

    # Manifests are read in path order, which need not be time order.
    storage.write(
        "manifests/2026-12-14/b.jsonl",
        (record("u1", "old", 8, FileStatus.UPLOADED) + "\n").encode(),
    )
    storage.write(
        "manifests/2026-12-14/a.jsonl",
        "\n".join(
            [
                record("u1", "new", 9, FileStatus.UPLOADED),
                record("u1", "x", 10, FileStatus.UNCHANGED),
                record("u2", "other", 9, FileStatus.UPLOADED),
            ]
        ).encode(),
    )

    assert EdgarIngestionService.load_latest_hashes(storage) == {
        "u1": "new",
        "u2": "other",
    }
