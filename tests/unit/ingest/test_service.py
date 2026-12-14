import hashlib
from datetime import UTC, datetime
from pathlib import Path

import pytest

from xbrl_lakehouse.common.schemas import Company
from xbrl_lakehouse.ingest.schemas import FileStatus, IngestRun, ManifestRecord
from xbrl_lakehouse.ingest.service import (
    ingest_edgar,
    load_latest_hashes,
    manifest_path,
)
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


class FakeSec:
    """Serves documents by (dataset, cik). A value that is an exception is raised."""

    def __init__(self, documents: dict[tuple[str, int], bytes | SecError]) -> None:
        self.documents = documents

    def get_submissions(self, cik: int) -> SecDocument:
        return self._get("submissions", cik)

    def get_company_facts(self, cik: int) -> SecDocument:
        return self._get("companyfacts", cik)

    def _get(self, dataset: str, cik: int) -> SecDocument:
        value = self.documents[(dataset, cik)]
        if isinstance(value, SecError):
            raise value
        return SecDocument(
            url=f"https://sec.test/{dataset}/{cik}", content=value, last_modified=None
        )


def run_at(hour: int, suffix: str) -> IngestRun:
    return IngestRun(
        run_id=f"run-{suffix}", started_at=datetime(2026, 12, 14, hour, tzinfo=UTC)
    )


def read_manifest(storage: LocalStorage, run: IngestRun) -> list[ManifestRecord]:
    lines = storage.read(manifest_path(run)).decode().splitlines()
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
    sec = FakeSec(
        {("submissions", 320193): b"subs", ("companyfacts", 320193): b"facts"}
    )
    run = run_at(9, "a")

    result = ingest_edgar(sec, storage, [APPLE], run, clock=lambda: FETCHED_AT)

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


def test_unchanged_files_are_recorded_but_not_uploaded_again(
    storage: LocalStorage,
) -> None:
    sec = FakeSec(
        {("submissions", 320193): b"subs", ("companyfacts", 320193): b"facts"}
    )
    ingest_edgar(sec, storage, [APPLE], run_at(9, "a"))

    sec.documents[("submissions", 320193)] = b"subs with a new 8-K"
    second = run_at(10, "b")
    result = ingest_edgar(sec, storage, [APPLE], second)

    assert storage.list_files("edgar/2026-12-14/run-b") == [
        "edgar/2026-12-14/run-b/submissions_CIK0000320193.json"
    ]
    statuses = {r.dataset: r.status for r in read_manifest(storage, second)}
    assert statuses == {
        "submissions": FileStatus.UPLOADED,
        "companyfacts": FileStatus.UNCHANGED,
    }
    assert result.records[1].path is None


def test_a_file_that_changes_back_is_uploaded_again(storage: LocalStorage) -> None:
    sec = FakeSec({("submissions", 320193): b"v1", ("companyfacts", 320193): b"facts"})
    ingest_edgar(sec, storage, [APPLE], run_at(8, "a"))
    sec.documents[("submissions", 320193)] = b"v2"
    ingest_edgar(sec, storage, [APPLE], run_at(9, "b"))
    sec.documents[("submissions", 320193)] = b"v1"

    result = ingest_edgar(sec, storage, [APPLE], run_at(10, "c"))

    assert result.records[0].status is FileStatus.UPLOADED


def test_a_failed_file_does_not_stop_the_run(storage: LocalStorage) -> None:
    sec = FakeSec(
        {
            ("submissions", 320193): b"subs",
            ("companyfacts", 320193): SecNotFoundError("no XBRL data"),
            ("submissions", 104169): b"wmt subs",
            ("companyfacts", 104169): b"wmt facts",
        }
    )

    result = ingest_edgar(sec, storage, [APPLE, WALMART], run_at(9, "a"))

    assert result.failures == ["AAPL companyfacts: no XBRL data"]
    assert result.count(FileStatus.UPLOADED) == 3


def test_access_denied_stops_the_run_but_keeps_the_manifest(
    storage: LocalStorage,
) -> None:
    sec = FakeSec(
        {
            ("submissions", 320193): b"subs",
            ("companyfacts", 320193): SecAccessDeniedError("403"),
            ("submissions", 104169): b"never fetched",
        }
    )
    run = run_at(9, "a")

    with pytest.raises(SecAccessDeniedError):
        ingest_edgar(sec, storage, [APPLE, WALMART], run)

    assert [r.dataset for r in read_manifest(storage, run)] == ["submissions"]


def test_no_manifest_when_nothing_was_fetched(storage: LocalStorage) -> None:
    sec = FakeSec({("submissions", 320193): SecNotFoundError("gone")})
    sec.documents[("companyfacts", 320193)] = SecNotFoundError("gone")

    result = ingest_edgar(sec, storage, [APPLE], run_at(9, "a"))

    assert result.manifest_location is None
    assert storage.list_files("manifests") == []


def test_latest_hash_is_the_most_recent_upload(storage: LocalStorage) -> None:
    def record(sha: str, hour: int, status: FileStatus) -> str:
        return ManifestRecord(
            ingest_run_id="r",
            source="edgar",
            dataset="companyfacts",
            entity_id="0000320193",
            source_url="u",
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
        (record("old", 8, FileStatus.UPLOADED) + "\n").encode(),
    )
    storage.write(
        "manifests/2026-12-14/a.jsonl",
        (
            record("new", 9, FileStatus.UPLOADED)
            + "\n"
            + record("x", 10, FileStatus.UNCHANGED)
            + "\n"
        ).encode(),
    )

    assert load_latest_hashes(storage) == {
        ("edgar", "companyfacts", "0000320193"): "new"
    }
