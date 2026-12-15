import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from xbrl_lakehouse.common.schemas import Company
from xbrl_lakehouse.ingest.manifest import ManifestStore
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

    def get_submissions_history_file(self, name: str) -> SecDocument:
        return self._get(name, f"https://sec.test/submissions/{name}")

    def get_company_facts(self, cik: int) -> SecDocument:
        return self._get(("companyfacts", cik), f"https://sec.test/companyfacts/{cik}")

    def _get(self, key: object, url: str) -> SecDocument:
        self.requests.append(key)
        value = self.documents[key]
        if isinstance(value, SecError):
            # SecClient errors name the URL they concern.
            value.url = url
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
    return ManifestStore(storage).read(ManifestStore.path(run))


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

    run = run_at(9, "a")
    result = EdgarIngestionService(sec, storage, run).ingest([APPLE, WALMART])

    assert result.failures == ["AAPL companyfacts: no XBRL data"]
    assert result.count(FileStatus.UPLOADED) == 3
    failed = [r for r in read_manifest(storage, run) if r.status is FileStatus.FAILED]
    assert len(failed) == 1
    assert failed[0].dataset == "companyfacts"
    assert failed[0].entity_id == "0000320193"
    assert failed[0].source_url == "https://sec.test/companyfacts/320193"
    assert failed[0].error == "SecNotFoundError: no XBRL data"
    assert (failed[0].path, failed[0].sha256, failed[0].size_bytes) == (None,) * 3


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

    run = run_at(9, "a")

    result = EdgarIngestionService(sec, storage, run).ingest([WALMART])

    assert result.count(FileStatus.UPLOADED) == 2
    assert len(result.failures) == 1
    assert result.failures[0].startswith("WMT submissions: ")
    # The file is kept, and the manifest says it could not be read, so the
    # failure shows in ops.ingest_manifest as well as in the exit status.
    uploaded, failed, _ = read_manifest(storage, run)
    assert uploaded.status is FileStatus.UPLOADED
    assert failed.status is FileStatus.FAILED
    assert (failed.dataset, failed.source_url) == (
        uploaded.dataset,
        uploaded.source_url,
    )
    assert failed.path is None
    assert failed.error is not None
    assert failed.error.startswith("SecResponseError: ")
    assert failed.fetched_at >= uploaded.fetched_at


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

    service = EdgarIngestionService(sec, storage, run)
    with pytest.raises(SecAccessDeniedError):
        service.ingest([APPLE, WALMART])

    assert [(r.dataset, r.status) for r in read_manifest(storage, run)] == [
        ("submissions", FileStatus.UPLOADED),
        ("companyfacts", FileStatus.FAILED),
    ]
    assert service.result.manifest_location == storage.location(ManifestStore.path(run))


def test_a_run_where_every_download_failed_still_writes_a_manifest(
    storage: LocalStorage,
) -> None:
    sec = FakeSec(
        {
            ("submissions", 320193): SecNotFoundError("gone"),
            ("companyfacts", 320193): SecNotFoundError("gone"),
        }
    )
    run = run_at(9, "a")

    EdgarIngestionService(sec, storage, run).ingest([APPLE])

    statuses = [r.status for r in read_manifest(storage, run)]
    assert statuses == [FileStatus.FAILED, FileStatus.FAILED]


def test_no_manifest_when_no_company_was_given(storage: LocalStorage) -> None:
    result = EdgarIngestionService(apple_sec(), storage, run_at(9, "a")).ingest([])

    assert result.manifest_location is None
    assert storage.list_files("manifests") == []


class FailingStorage(LocalStorage):
    """LocalStorage whose writes fail for paths containing any of `fail_on`."""

    def __init__(self, root: Path, *fail_on: str) -> None:
        super().__init__(root)
        self.fail_on = fail_on

    def write(self, path: str, data: bytes) -> None:
        if any(part in path for part in self.fail_on):
            raise OSError(f"cannot write {path}")
        super().write(path, data)


def test_a_storage_error_stops_the_run_and_the_manifest_keeps_earlier_uploads(
    tmp_path: Path,
) -> None:
    storage = FailingStorage(tmp_path, "companyfacts_CIK0000320193")
    run = run_at(9, "a")
    sec = apple_sec()
    sec.documents[("submissions", 104169)] = submissions(104169)

    with pytest.raises(OSError, match="cannot write"):
        EdgarIngestionService(sec, storage, run).ingest([APPLE, WALMART])

    records = read_manifest(storage, run)
    assert [(r.dataset, r.status) for r in records] == [
        ("submissions", FileStatus.UPLOADED)
    ]
    assert ("submissions", 104169) not in sec.requests


def test_a_failing_manifest_write_does_not_hide_the_error_that_stopped_the_run(
    tmp_path: Path,
) -> None:
    storage = FailingStorage(tmp_path, "companyfacts_", "manifests/")

    with pytest.raises(OSError, match="companyfacts_") as raised:
        EdgarIngestionService(apple_sec(), storage, run_at(9, "a")).ingest([APPLE])

    notes = getattr(raised.value, "__notes__", [])
    assert len(notes) == 1
    assert "manifest for run run-a could not be written" in notes[0]
    assert "1 uploaded files have no manifest record" in notes[0]


def test_a_failing_manifest_write_after_a_clean_run_is_raised(
    tmp_path: Path,
) -> None:
    storage = FailingStorage(tmp_path, "manifests/")

    with pytest.raises(OSError, match="manifests/"):
        EdgarIngestionService(apple_sec(), storage, run_at(9, "a")).ingest([APPLE])
