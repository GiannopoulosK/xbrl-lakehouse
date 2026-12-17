import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from xbrl_lakehouse.common.schemas import EdgarCompany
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

APPLE = EdgarCompany(source="edgar", cik=320193, ticker="AAPL", name="Apple Inc.")
WALMART = EdgarCompany(source="edgar", cik=104169, ticker="WMT", name="Walmart Inc.")
FETCHED_AT = datetime(2026, 12, 14, 9, 0, tzinfo=UTC)
WMT_HISTORY = "CIK0000104169-submissions-001.json"


def submissions(*history: str, cik: int, note: str = "") -> bytes:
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
    """Serves documents by key: ("submissions", cik), ("companyfacts", cik),
    ("fsds", quarter) or a history file name. A value that is an exception is
    raised instead."""

    def __init__(self, *, documents: dict[object, bytes | SecError]) -> None:
        self.documents = documents
        self.requests: list[object] = []
        # Last-Modified of each data sets quarter, and the If-Modified-Since
        # value of each request for one.
        self.modified: dict[str, str] = {}
        self.conditions: list[str | None] = []

    def get_submissions(self, *, cik: int) -> SecDocument:
        return self._get(
            key=("submissions", cik), url=f"https://sec.test/submissions/{cik}"
        )

    def get_submissions_history_file(self, *, name: str) -> SecDocument:
        return self._get(key=name, url=f"https://sec.test/submissions/{name}")

    def get_company_facts(self, *, cik: int) -> SecDocument:
        return self._get(
            key=("companyfacts", cik), url=f"https://sec.test/companyfacts/{cik}"
        )

    def get_financial_statements(
        self, *, quarter: str, if_modified_since: str | None = None
    ) -> SecDocument | None:
        """Served with Last-Modified from `modified`; None when it matches
        if_modified_since, as the SEC answers 304."""
        key = ("fsds", quarter)
        self.conditions.append(if_modified_since)
        last_modified = self.modified.get(quarter)
        if if_modified_since is not None and if_modified_since == last_modified:
            self.requests.append(key)
            return None
        document = self._get(key=key, url=f"https://sec.test/fsds/{quarter}.zip")
        return document.model_copy(update={"last_modified": last_modified})

    def _get(self, *, key: object, url: str) -> SecDocument:
        self.requests.append(key)
        value = self.documents[key]
        if isinstance(value, SecError):
            # SecClient errors name the URL they concern.
            value.url = url
            raise value
        return SecDocument(url=url, content=value, last_modified=None)


def apple_sec() -> FakeSec:
    return FakeSec(
        documents={
            ("submissions", 320193): submissions(cik=320193),
            ("companyfacts", 320193): b"facts",
        }
    )


def run_at(*, hour: int, suffix: str) -> IngestRun:
    return IngestRun(
        run_id=f"run-{suffix}", started_at=datetime(2026, 12, 14, hour, tzinfo=UTC)
    )


def read_manifest(*, storage: LocalStorage, run: IngestRun) -> list[ManifestRecord]:
    return ManifestStore(storage=storage).read(path=ManifestStore.path(run=run))


@pytest.fixture
def storage(tmp_path: Path) -> LocalStorage:
    return LocalStorage(root=tmp_path)


def test_run_id_is_sortable_and_unique() -> None:
    now = datetime(2026, 12, 14, 9, 30, 5, tzinfo=UTC)

    first, second = IngestRun.start(now=now), IngestRun.start(now=now)

    assert first.run_id.startswith("20261214T093005Z-")
    assert first.run_id != second.run_id
    assert first.ingest_date == "2026-12-14"


def test_first_run_uploads_every_file_and_writes_the_manifest(
    storage: LocalStorage,
) -> None:
    run = run_at(hour=9, suffix="a")

    service = EdgarIngestionService(
        source=apple_sec(), storage=storage, run=run, clock=lambda: FETCHED_AT
    )

    result = service.ingest(companies=[APPLE])

    assert storage.list_files(prefix="edgar") == [
        "edgar/2026-12-14/run-a/companyfacts_CIK0000320193.json",
        "edgar/2026-12-14/run-a/submissions_CIK0000320193.json",
    ]
    assert (
        storage.read(path="edgar/2026-12-14/run-a/companyfacts_CIK0000320193.json")
        == b"facts"
    )
    assert result.count(status=FileStatus.UPLOADED) == 2
    assert result.failures == []
    assert result.manifest_location == storage.location(
        path="manifests/2026-12-14/run-a.jsonl"
    )

    facts = read_manifest(storage=storage, run=run)[1]
    assert facts.dataset == "companyfacts"
    assert facts.entity_id == "0000320193"
    assert facts.sha256 == hashlib.sha256(b"facts").hexdigest()
    assert facts.size_bytes == 5
    assert facts.path == storage.location(
        path="edgar/2026-12-14/run-a/companyfacts_CIK0000320193.json"
    )
    assert facts.source_url == "https://sec.test/companyfacts/320193"
    assert facts.fetched_at == FETCHED_AT


def test_history_files_are_downloaded_after_the_submissions(
    storage: LocalStorage,
) -> None:
    sec = FakeSec(
        documents={
            ("submissions", 104169): submissions(WMT_HISTORY, cik=104169),
            WMT_HISTORY: b"older filings",
            ("companyfacts", 104169): b"facts",
        }
    )
    run = run_at(hour=9, suffix="a")

    EdgarIngestionService(source=sec, storage=storage, run=run).ingest(
        companies=[WALMART]
    )

    assert sec.requests == [
        ("submissions", 104169),
        WMT_HISTORY,
        ("companyfacts", 104169),
    ]
    assert (
        storage.read(path=f"edgar/2026-12-14/run-a/submissions_history_{WMT_HISTORY}")
        == b"older filings"
    )
    history = read_manifest(storage=storage, run=run)[1]
    assert history.dataset == "submissions_history"
    assert history.entity_id == "0000104169"
    assert history.source_url == f"https://sec.test/submissions/{WMT_HISTORY}"


def test_unchanged_files_are_recorded_but_not_uploaded_again(
    storage: LocalStorage,
) -> None:
    sec = FakeSec(
        documents={
            ("submissions", 104169): submissions(WMT_HISTORY, cik=104169),
            WMT_HISTORY: b"older filings",
            ("companyfacts", 104169): b"facts",
        }
    )
    EdgarIngestionService(
        source=sec, storage=storage, run=run_at(hour=9, suffix="a")
    ).ingest(companies=[WALMART])

    sec.documents[("submissions", 104169)] = submissions(
        WMT_HISTORY, cik=104169, note="new 8-K"
    )
    second = run_at(hour=10, suffix="b")
    result = EdgarIngestionService(source=sec, storage=storage, run=second).ingest(
        companies=[WALMART]
    )

    assert storage.list_files(prefix="edgar/2026-12-14/run-b") == [
        "edgar/2026-12-14/run-b/submissions_CIK0000104169.json"
    ]
    statuses = {r.dataset: r.status for r in read_manifest(storage=storage, run=second)}
    assert statuses == {
        "submissions": FileStatus.UPLOADED,
        "submissions_history": FileStatus.UNCHANGED,
        "companyfacts": FileStatus.UNCHANGED,
    }
    assert result.records[2].path is None


def test_a_file_that_changes_back_is_uploaded_again(storage: LocalStorage) -> None:
    sec = apple_sec()
    EdgarIngestionService(
        source=sec, storage=storage, run=run_at(hour=8, suffix="a")
    ).ingest(companies=[APPLE])
    sec.documents[("companyfacts", 320193)] = b"v2"
    EdgarIngestionService(
        source=sec, storage=storage, run=run_at(hour=9, suffix="b")
    ).ingest(companies=[APPLE])
    sec.documents[("companyfacts", 320193)] = b"facts"

    result = EdgarIngestionService(
        source=sec, storage=storage, run=run_at(hour=10, suffix="c")
    ).ingest(companies=[APPLE])

    assert result.records[1].status is FileStatus.UPLOADED


def exxon_with_quarters(*quarters: str) -> EdgarCompany:
    return EdgarCompany(
        source="edgar",
        cik=34088,
        ticker="XOM",
        name="Exxon Mobil Corporation",
        fsds_quarters=quarters,
    )


def fsds_sec(*companies: EdgarCompany) -> FakeSec:
    documents: dict[object, bytes | SecError] = {("fsds", "2025q1"): b"zip"}
    for company in companies:
        documents[("submissions", company.cik)] = submissions(cik=company.cik)
        documents[("companyfacts", company.cik)] = b"facts"
    sec = FakeSec(documents=documents)
    sec.modified["2025q1"] = "Thu, 10 Apr 2025 17:48:03 GMT"
    return sec


def test_a_data_sets_quarter_is_fetched_once_for_every_company_that_lists_it(
    storage: LocalStorage,
) -> None:
    exxon = exxon_with_quarters("2025q1")
    apple = APPLE.model_copy(update={"fsds_quarters": ("2025q1",)})
    sec = fsds_sec(exxon, apple)
    run = run_at(hour=9, suffix="a")

    EdgarIngestionService(source=sec, storage=storage, run=run).ingest(
        companies=[exxon, apple]
    )

    assert sec.requests.count(("fsds", "2025q1")) == 1
    assert storage.read(path="edgar/2026-12-14/run-a/fsds_2025q1.zip") == b"zip"
    (record,) = [
        r for r in read_manifest(storage=storage, run=run) if r.dataset == "fsds"
    ]
    assert (record.entity_id, record.status, record.last_modified) == (
        "0000034088",
        FileStatus.UPLOADED,
        "Thu, 10 Apr 2025 17:48:03 GMT",
    )


def test_an_unchanged_quarter_is_not_downloaded_again(storage: LocalStorage) -> None:
    exxon = exxon_with_quarters("2025q1")
    sec = fsds_sec(exxon)
    first = EdgarIngestionService(
        source=sec, storage=storage, run=run_at(hour=9, suffix="a")
    ).ingest(companies=[exxon])
    second_run = run_at(hour=10, suffix="b")

    second = EdgarIngestionService(
        source=sec, storage=storage, run=second_run, clock=lambda: FETCHED_AT
    ).ingest(companies=[exxon])

    assert sec.conditions == [None, "Thu, 10 Apr 2025 17:48:03 GMT"]
    assert storage.list_files(prefix="edgar/2026-12-14/run-b") == []
    uploaded = next(r for r in first.records if r.dataset == "fsds")
    unchanged = next(r for r in second.records if r.dataset == "fsds")
    assert unchanged.model_dump(
        exclude={"path", "status", "ingest_run_id", "fetched_at"}
    ) == (
        uploaded.model_dump(exclude={"path", "status", "ingest_run_id", "fetched_at"})
    )
    assert (unchanged.status, unchanged.path, unchanged.ingest_run_id) == (
        FileStatus.UNCHANGED,
        None,
        "run-b",
    )
    assert unchanged.fetched_at == FETCHED_AT
    assert ManifestStore(storage=storage).landed_files(records=[unchanged]) == [
        uploaded
    ]


def test_a_republished_quarter_is_uploaded_again(storage: LocalStorage) -> None:
    exxon = exxon_with_quarters("2025q1")
    sec = fsds_sec(exxon)
    EdgarIngestionService(
        source=sec, storage=storage, run=run_at(hour=9, suffix="a")
    ).ingest(companies=[exxon])
    sec.modified["2025q1"] = "Fri, 27 Dec 2025 18:11:49 GMT"
    sec.documents[("fsds", "2025q1")] = b"zip, republished"

    EdgarIngestionService(
        source=sec, storage=storage, run=run_at(hour=10, suffix="b")
    ).ingest(companies=[exxon])

    assert (
        storage.read(path="edgar/2026-12-14/run-b/fsds_2025q1.zip")
        == b"zip, republished"
    )


def test_a_failed_file_does_not_stop_the_run(storage: LocalStorage) -> None:
    sec = FakeSec(
        documents={
            ("submissions", 320193): submissions(cik=320193),
            ("companyfacts", 320193): SecNotFoundError(message="no XBRL data"),
            ("submissions", 104169): submissions(cik=104169),
            ("companyfacts", 104169): b"wmt facts",
        }
    )

    run = run_at(hour=9, suffix="a")
    result = EdgarIngestionService(source=sec, storage=storage, run=run).ingest(
        companies=[APPLE, WALMART]
    )

    assert result.failures == ["AAPL companyfacts: no XBRL data"]
    assert result.count(status=FileStatus.UPLOADED) == 3
    failed = [
        r
        for r in read_manifest(storage=storage, run=run)
        if r.status is FileStatus.FAILED
    ]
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
        documents={
            ("submissions", 104169): SecNotFoundError(message="gone"),
            ("companyfacts", 104169): b"facts",
        }
    )

    result = EdgarIngestionService(
        source=sec, storage=storage, run=run_at(hour=9, suffix="a")
    ).ingest(companies=[WALMART])

    assert sec.requests == [("submissions", 104169), ("companyfacts", 104169)]
    assert result.failures == ["WMT submissions: gone"]


def test_unreadable_submissions_are_kept_and_reported(storage: LocalStorage) -> None:
    sec = FakeSec(
        documents={
            ("submissions", 104169): b"<html>maintenance</html>",
            ("companyfacts", 104169): b"facts",
        }
    )

    run = run_at(hour=9, suffix="a")

    result = EdgarIngestionService(source=sec, storage=storage, run=run).ingest(
        companies=[WALMART]
    )

    assert result.count(status=FileStatus.UPLOADED) == 2
    assert len(result.failures) == 1
    assert result.failures[0].startswith("WMT submissions: ")
    # The file is kept, and the manifest says it could not be read, so the
    # failure shows in ops.ingest_manifest as well as in the exit status.
    uploaded, failed, _ = read_manifest(storage=storage, run=run)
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
        documents={
            ("submissions", 320193): submissions(cik=320193),
            ("companyfacts", 320193): SecAccessDeniedError(message="403"),
            ("submissions", 104169): submissions(cik=104169),
        }
    )
    run = run_at(hour=9, suffix="a")

    service = EdgarIngestionService(source=sec, storage=storage, run=run)
    with pytest.raises(SecAccessDeniedError):
        service.ingest(companies=[APPLE, WALMART])

    assert [(r.dataset, r.status) for r in read_manifest(storage=storage, run=run)] == [
        ("submissions", FileStatus.UPLOADED),
        ("companyfacts", FileStatus.FAILED),
    ]
    assert service.result.manifest_location == storage.location(
        path=ManifestStore.path(run=run)
    )


def test_a_run_where_every_download_failed_still_writes_a_manifest(
    storage: LocalStorage,
) -> None:
    sec = FakeSec(
        documents={
            ("submissions", 320193): SecNotFoundError(message="gone"),
            ("companyfacts", 320193): SecNotFoundError(message="gone"),
        }
    )
    run = run_at(hour=9, suffix="a")

    EdgarIngestionService(source=sec, storage=storage, run=run).ingest(
        companies=[APPLE]
    )

    statuses = [r.status for r in read_manifest(storage=storage, run=run)]
    assert statuses == [FileStatus.FAILED, FileStatus.FAILED]


def test_no_manifest_when_no_company_was_given(storage: LocalStorage) -> None:
    result = EdgarIngestionService(
        source=apple_sec(), storage=storage, run=run_at(hour=9, suffix="a")
    ).ingest(companies=[])

    assert result.manifest_location is None
    assert storage.list_files(prefix="manifests") == []


class FailingStorage(LocalStorage):
    """LocalStorage whose writes fail for paths containing any of `fail_on`."""

    def __init__(self, *fail_on: str, root: Path) -> None:
        super().__init__(root=root)
        self.fail_on = fail_on

    def write(self, *, path: str, data: bytes) -> None:
        if any(part in path for part in self.fail_on):
            raise OSError(f"cannot write {path}")
        super().write(path=path, data=data)


def test_a_storage_error_stops_the_run_and_the_manifest_keeps_earlier_uploads(
    tmp_path: Path,
) -> None:
    storage = FailingStorage("companyfacts_CIK0000320193", root=tmp_path)
    run = run_at(hour=9, suffix="a")
    sec = apple_sec()
    sec.documents[("submissions", 104169)] = submissions(cik=104169)

    with pytest.raises(OSError, match="cannot write"):
        EdgarIngestionService(source=sec, storage=storage, run=run).ingest(
            companies=[APPLE, WALMART]
        )

    records = read_manifest(storage=storage, run=run)
    assert [(r.dataset, r.status) for r in records] == [
        ("submissions", FileStatus.UPLOADED)
    ]
    assert ("submissions", 104169) not in sec.requests


def test_a_failing_manifest_write_does_not_hide_the_error_that_stopped_the_run(
    tmp_path: Path,
) -> None:
    storage = FailingStorage("companyfacts_", "manifests/", root=tmp_path)

    with pytest.raises(OSError, match="companyfacts_") as raised:
        EdgarIngestionService(
            source=apple_sec(), storage=storage, run=run_at(hour=9, suffix="a")
        ).ingest(companies=[APPLE])

    notes = getattr(raised.value, "__notes__", [])
    assert len(notes) == 1
    assert "manifest for run run-a could not be written" in notes[0]
    assert "1 uploaded files have no manifest record" in notes[0]


def test_a_failing_manifest_write_after_a_clean_run_is_raised(
    tmp_path: Path,
) -> None:
    storage = FailingStorage("manifests/", root=tmp_path)

    with pytest.raises(OSError, match="manifests/"):
        EdgarIngestionService(
            source=apple_sec(), storage=storage, run=run_at(hour=9, suffix="a")
        ).ingest(companies=[APPLE])


def companies_numbered(*ciks: int) -> list[EdgarCompany]:
    return [EdgarCompany(source="edgar", cik=c, ticker=f"T{c}", name="N") for c in ciks]


def ingest_batch(
    *, storage: LocalStorage, sec: FakeSec, hour: int, limit: int
) -> list[int]:
    """Runs one batch of companies 1 to 4; the CIKs it asked for, in order."""
    sec.requests.clear()
    EdgarIngestionService(
        source=sec,
        storage=storage,
        run=run_at(hour=hour, suffix=str(hour)),
        clock=lambda: datetime(2026, 12, 14, hour, tzinfo=UTC),
    ).ingest(companies=companies_numbered(1, 2, 3, 4), limit=limit)
    return [
        r[1] for r in sec.requests if isinstance(r, tuple) and r[0] == "submissions"
    ]


def test_batches_take_new_companies_first_then_the_oldest(
    storage: LocalStorage,
) -> None:
    documents: dict[object, bytes | SecError] = {}
    for cik in (1, 2, 3, 4):
        documents["submissions", cik] = submissions(cik=cik)
        documents["companyfacts", cik] = b"facts %d" % cik
    sec = FakeSec(documents=documents)

    batches = [
        ingest_batch(storage=storage, sec=sec, hour=hour, limit=3) for hour in (1, 2, 3)
    ]

    # The second batch downloaded 1, 2 and 4 at the same moment: in the order given.
    assert batches == [[1, 2, 3], [4, 1, 2], [3, 1, 2]]


def test_a_failing_company_does_not_hold_up_the_next_batch(
    storage: LocalStorage,
) -> None:
    documents: dict[object, bytes | SecError] = {}
    for cik in (1, 2, 3, 4):
        documents["submissions", cik] = submissions(cik=cik)
        documents["companyfacts", cik] = b"facts %d" % cik
    documents["companyfacts", 1] = SecNotFoundError(message="gone")
    sec = FakeSec(documents=documents)

    batches = [
        ingest_batch(storage=storage, sec=sec, hour=hour, limit=2) for hour in (1, 2)
    ]

    assert batches == [[1, 2], [3, 4]]
    # Once no new company is left, it is tried again before the others.
    assert ingest_batch(storage=storage, sec=sec, hour=3, limit=2) == [1, 2]
