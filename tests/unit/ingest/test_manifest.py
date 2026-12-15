from datetime import UTC, datetime
from pathlib import Path

import pytest

from xbrl_lakehouse.ingest.manifest import ManifestStore
from xbrl_lakehouse.ingest.schemas import FileStatus, IngestRun, ManifestRecord
from xbrl_lakehouse.ingest.storage import LocalStorage


def record(
    url: str, sha: str, hour: int, status: FileStatus = FileStatus.UPLOADED
) -> ManifestRecord:
    uploaded = status is FileStatus.UPLOADED
    return ManifestRecord(
        ingest_run_id=f"run-{hour}",
        source="edgar",
        dataset="companyfacts",
        entity_id="0000320193",
        source_url=url,
        path=f"/landing/{url}-{hour}.json" if uploaded else None,
        sha256=sha,
        size_bytes=1,
        last_modified=None,
        fetched_at=datetime(2026, 12, 14, hour, tzinfo=UTC),
        status=status,
    )


def jsonl(*records: ManifestRecord) -> bytes:
    return "".join(r.model_dump_json() + "\n" for r in records).encode()


@pytest.fixture
def storage(tmp_path: Path) -> LocalStorage:
    return LocalStorage(tmp_path)


def test_write_then_read_round_trips(storage: LocalStorage) -> None:
    run = IngestRun(run_id="r1", started_at=datetime(2026, 12, 14, 9, tzinfo=UTC))
    records = [record("u1", "a", 9), record("u2", "b", 9, FileStatus.UNCHANGED)]

    location = ManifestStore(storage).write(run, records)

    assert location == storage.location("manifests/2026-12-14/r1.jsonl")
    assert ManifestStore(storage).read(ManifestStore.path(run)) == records


def test_parse_skips_blank_and_whitespace_lines() -> None:
    content = (
        b"\n" + jsonl(record("u1", "a", 9)) + b"   \n" + jsonl(record("u2", "b", 9))
    )

    assert [r.source_url for r in ManifestStore.parse(content)] == ["u1", "u2"]


def test_latest_upload_is_the_most_recent_per_url(storage: LocalStorage) -> None:
    # Manifests are read in path order, which need not be time order.
    storage.write("manifests/2026-12-14/b.jsonl", jsonl(record("u1", "old", 8)))
    storage.write(
        "manifests/2026-12-14/a.jsonl",
        jsonl(
            record("u1", "new", 9),
            record("u1", "x", 10, FileStatus.UNCHANGED),
            record("u2", "other", 9),
        ),
    )
    storage.write("manifests/2026-12-14/notes.txt", b"not a manifest")

    latest = ManifestStore(storage).latest_uploads()

    assert {url: r.sha256 for url, r in latest.items()} == {"u1": "new", "u2": "other"}


def test_landed_files_resolve_unchanged_records_to_the_upload_with_their_hash(
    storage: LocalStorage,
) -> None:
    first = record("u1", "a", 8)
    changed = record("u1", "b", 9)
    storage.write("manifests/2026-12-14/run-8.jsonl", jsonl(first))
    storage.write("manifests/2026-12-14/run-9.jsonl", jsonl(changed))
    # A later run saw u1 back at hash "a", and u2 uploaded for the first time.
    later = [record("u1", "a", 10, FileStatus.UNCHANGED), record("u2", "c", 10)]
    storage.write("manifests/2026-12-14/run-10.jsonl", jsonl(*later))

    landed = ManifestStore(storage).landed_files(later)

    assert landed == [first, later[1]]


def test_landed_files_reject_an_unchanged_record_with_no_upload(
    storage: LocalStorage,
) -> None:
    orphan = record("u1", "a", 10, FileStatus.UNCHANGED)

    with pytest.raises(ValueError, match="never uploaded"):
        ManifestStore(storage).landed_files([orphan])
