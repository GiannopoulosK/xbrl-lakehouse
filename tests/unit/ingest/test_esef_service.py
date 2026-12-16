import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from xbrl_lakehouse.common.schemas import EsefCompany
from xbrl_lakehouse.ingest.esef_service import EsefIngestionService
from xbrl_lakehouse.ingest.manifest import ManifestStore
from xbrl_lakehouse.ingest.schemas import FileStatus, IngestRun, ManifestRecord
from xbrl_lakehouse.ingest.storage import LocalStorage
from xbrl_lakehouse.integrations.xbrl_filings.errors import (
    XbrlFilingsError,
    XbrlFilingsNotFoundError,
    XbrlFilingsRequestError,
)
from xbrl_lakehouse.integrations.xbrl_filings.schemas import XbrlFilingsDocument

KONE_LEI = "2138001CNF45JP5XZK38"
KONE = EsefCompany(
    source="esef",
    lei=KONE_LEI,
    ticker="KNEBV",
    name="KONE Oyj",
    country="FI",
    fiscal_year_end="12-31",
)
FETCHED_AT = datetime(2026, 12, 14, 9, 0, tzinfo=UTC)
SITE = "https://xbrl.test"
EN = f"{KONE_LEI}-2025-12-31-ESEF-FI-0"
FI = f"{KONE_LEI}-2025-12-31-ESEF-FI-1"


def filing_entry(
    *, filing_id: str, period_end: str = "2025-12-31", **attributes: object
) -> object:
    return {
        "type": "filing",
        "id": filing_id,
        "attributes": {
            "fxo_id": filing_id,
            "period_end": period_end,
            "country": "FI",
            "json_url": f"/{filing_id}.json",
            **attributes,
        },
        "relationships": {"entity": {"data": {"type": "entity", "id": "1"}}},
    }


def index(*entries: object) -> bytes:
    entities = [{"type": "entity", "id": "1", "attributes": {"identifier": KONE_LEI}}]
    return json.dumps({"data": list(entries), "included": entities}).encode()


def report(*, language: str, revenue: str = "11245200000") -> bytes:
    facts = {
        "f1": {"value": revenue, "dimensions": {"concept": "ifrs-full:Revenue"}},
        "f2": {
            "value": "text",
            "dimensions": {
                "concept": "ifrs-full:NameOfReportingEntity",
                "language": language,
            },
        },
    }
    return json.dumps({"facts": facts}).encode()


class FakeSite:
    """Serves files by URL path: /indexes/filings-{year}.json or a filing's
    json_url. A missing index year answers 404; a value that is an exception is
    raised. A file whose Last-Modified (in `modified`) matches the request's
    If-Modified-Since answers None, as the site answers 304."""

    def __init__(self, *, files: dict[str, bytes | XbrlFilingsError]) -> None:
        self.files = files
        self.modified: dict[str, str] = {}
        self.requests: list[tuple[str, str | None]] = []

    def index_url(self, *, year: int) -> str:
        return f"{SITE}/indexes/filings-{year}.json"

    def file_url(self, *, path: str) -> str:
        return f"{SITE}{path}"

    def get_index(
        self, *, year: int, if_modified_since: str | None = None
    ) -> XbrlFilingsDocument | None:
        path = f"/indexes/filings-{year}.json"
        if path not in self.files:
            self.requests.append((path, if_modified_since))
            raise XbrlFilingsNotFoundError(message="404", url=f"{SITE}{path}")
        return self.get_file(path=path, if_modified_since=if_modified_since)

    def get_file(
        self, *, path: str, if_modified_since: str | None = None
    ) -> XbrlFilingsDocument | None:
        self.requests.append((path, if_modified_since))
        value = self.files[path]
        if isinstance(value, XbrlFilingsError):
            value.url = f"{SITE}{path}"
            raise value
        last_modified = self.modified.get(path)
        if if_modified_since is not None and if_modified_since == last_modified:
            return None
        return XbrlFilingsDocument(
            url=f"{SITE}{path}", content=value, last_modified=last_modified
        )


def two_copies() -> FakeSite:
    """KONE's 2025 report in Finnish and in English, and a half-year report."""
    site = FakeSite(
        files={
            "/indexes/filings-2025.json": index(
                filing_entry(filing_id=EN, published="2026-02-03"),
                filing_entry(filing_id=FI, published="2026-02-03"),
                filing_entry(
                    filing_id=f"{KONE_LEI}-2025-06-30-ESEF-FI-0",
                    period_end="2025-06-30",
                ),
            ),
            # FI-0 is the English copy: the file name does not say.
            f"/{EN}.json": report(language="en"),
            f"/{FI}.json": report(language="fi"),
        }
    )
    site.modified = dict.fromkeys(site.files, "Mon, 14 Dec 2026 06:00:00 GMT")
    return site


def run_at(*, hour: int, suffix: str) -> IngestRun:
    return IngestRun(
        run_id=f"run-{suffix}", started_at=datetime(2026, 12, 14, hour, tzinfo=UTC)
    )


def ingest(
    *, site: FakeSite, storage: LocalStorage, run: IngestRun
) -> list[ManifestRecord]:
    service = EsefIngestionService(
        source=site, storage=storage, run=run, first_year=2025, clock=lambda: FETCHED_AT
    )
    result = service.ingest(companies=[KONE])
    assert result.manifest_location is not None
    return ManifestStore(storage=storage).read(path=ManifestStore.path(run=run))


def statuses(*, records: list[ManifestRecord]) -> dict[str, FileStatus]:
    return {str(r.source_url).removeprefix(SITE): r.status for r in records}


@pytest.fixture
def storage(tmp_path: Path) -> LocalStorage:
    return LocalStorage(root=tmp_path)


def test_the_english_copy_of_the_annual_report_is_kept(storage: LocalStorage) -> None:
    site = two_copies()

    records = ingest(site=site, storage=storage, run=run_at(hour=9, suffix="a"))

    assert storage.list_files(prefix="esef") == [
        "esef/2026-12-14/run-a/index_filings-2025.json",
        f"esef/2026-12-14/run-a/xbrl_json_{EN}.json",
    ]
    assert statuses(records=records) == {
        "/indexes/filings-2025.json": FileStatus.UPLOADED,
        f"/{EN}.json": FileStatus.UPLOADED,
        f"/{FI}.json": FileStatus.SKIPPED,
    }
    by_url = {r.source_url: r for r in records}
    index_record = by_url[f"{SITE}/indexes/filings-2025.json"]
    assert index_record.entity_id == "all"
    assert index_record.dataset == "index"
    kept = by_url[f"{SITE}/{EN}.json"]
    assert kept.entity_id == KONE_LEI
    assert kept.dataset == "xbrl_json"
    assert kept.sha256 == hashlib.sha256(report(language="en")).hexdigest()
    skipped = by_url[f"{SITE}/{FI}.json"]
    assert skipped.path is None
    assert skipped.sha256 == hashlib.sha256(report(language="fi")).hexdigest()
    # The half-year report is not an annual one: never asked for.
    assert f"/{KONE_LEI}-2025-06-30-ESEF-FI-0.json" not in dict(site.requests)
    # 2026 has no index file yet.
    assert ("/indexes/filings-2026.json", None) in site.requests


def test_a_second_run_asks_only_for_changes(storage: LocalStorage) -> None:
    site = two_copies()
    ingest(site=site, storage=storage, run=run_at(hour=9, suffix="a"))
    site.requests.clear()

    records = ingest(site=site, storage=storage, run=run_at(hour=10, suffix="b"))

    assert storage.list_files(prefix="esef/2026-12-14/run-b") == []
    assert statuses(records=records) == {
        "/indexes/filings-2025.json": FileStatus.UNCHANGED,
        f"/{EN}.json": FileStatus.UNCHANGED,
        f"/{FI}.json": FileStatus.SKIPPED,
    }
    assert all(since is not None for path, since in site.requests if "2025" in path)


def test_the_kept_copy_stays_kept_when_a_better_one_appears(
    storage: LocalStorage,
) -> None:
    site = two_copies()
    site.files[f"/{EN}.json"] = report(language="fi")
    ingest(site=site, storage=storage, run=run_at(hour=9, suffix="a"))
    # FI-0 was kept by filing ID, both being Finnish. FI-1 is now English.
    site.files[f"/{FI}.json"] = report(language="en")
    site.modified[f"/{FI}.json"] = "Tue, 15 Dec 2026 06:00:00 GMT"

    records = ingest(site=site, storage=storage, run=run_at(hour=10, suffix="b"))

    assert statuses(records=records)[f"/{EN}.json"] is FileStatus.UNCHANGED
    assert statuses(records=records)[f"/{FI}.json"] is FileStatus.SKIPPED


def test_a_republished_kept_copy_is_uploaded_again(storage: LocalStorage) -> None:
    site = two_copies()
    ingest(site=site, storage=storage, run=run_at(hour=9, suffix="a"))
    site.files[f"/{EN}.json"] = report(language="en", revenue="11245300000")
    site.modified[f"/{EN}.json"] = "Tue, 15 Dec 2026 06:00:00 GMT"

    records = ingest(site=site, storage=storage, run=run_at(hour=10, suffix="b"))

    assert storage.list_files(prefix="esef/2026-12-14/run-b") == [
        f"esef/2026-12-14/run-b/xbrl_json_{EN}.json"
    ]
    assert statuses(records=records)[f"/{EN}.json"] is FileStatus.UPLOADED


def test_a_failed_report_is_recorded_and_does_not_switch_copies(
    storage: LocalStorage,
) -> None:
    site = two_copies()
    ingest(site=site, storage=storage, run=run_at(hour=9, suffix="a"))
    site.files[f"/{EN}.json"] = XbrlFilingsRequestError(message="returned 503")
    site.modified[f"/{FI}.json"] = "Tue, 15 Dec 2026 06:00:00 GMT"

    service = EsefIngestionService(
        source=site,
        storage=storage,
        run=run_at(hour=10, suffix="b"),
        first_year=2025,
        clock=lambda: FETCHED_AT,
    )
    result = service.ingest(companies=[KONE])

    assert result.failures == [f"{KONE_LEI} xbrl_json: returned 503"]
    records = ManifestStore(storage=storage).read(
        path=ManifestStore.path(run=run_at(hour=10, suffix="b"))
    )
    assert statuses(records=records) == {
        "/indexes/filings-2025.json": FileStatus.UNCHANGED,
        f"/{EN}.json": FileStatus.FAILED,
        f"/{FI}.json": FileStatus.SKIPPED,
    }
    assert storage.list_files(prefix="esef/2026-12-14/run-b") == []


def test_a_failed_index_is_recorded_and_the_run_goes_on(
    storage: LocalStorage,
) -> None:
    site = two_copies()
    site.files["/indexes/filings-2024.json"] = XbrlFilingsRequestError(
        message="returned 500"
    )
    service = EsefIngestionService(
        source=site,
        storage=storage,
        run=run_at(hour=9, suffix="a"),
        first_year=2024,
        clock=lambda: FETCHED_AT,
    )

    result = service.ingest(companies=[KONE])

    assert result.failures == ["all index: returned 500"]
    assert result.count(status=FileStatus.UPLOADED) == 2


def test_an_unreadable_index_is_kept_and_reported(storage: LocalStorage) -> None:
    site = FakeSite(files={"/indexes/filings-2025.json": b"<html>busy</html>"})
    service = EsefIngestionService(
        source=site,
        storage=storage,
        run=run_at(hour=9, suffix="a"),
        first_year=2025,
        clock=lambda: FETCHED_AT,
    )

    result = service.ingest(companies=[KONE])

    assert len(result.failures) == 1
    assert "not an index file" in result.failures[0]
    assert storage.list_files(prefix="esef") == [
        "esef/2026-12-14/run-a/index_filings-2025.json"
    ]
