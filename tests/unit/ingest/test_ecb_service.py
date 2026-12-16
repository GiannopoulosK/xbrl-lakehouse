from datetime import UTC, datetime
from pathlib import Path

import pytest

from xbrl_lakehouse.ingest.ecb_service import EcbIngestionService
from xbrl_lakehouse.ingest.manifest import ManifestStore
from xbrl_lakehouse.ingest.schemas import FileStatus, IngestRun, ManifestRecord
from xbrl_lakehouse.ingest.storage import LocalStorage
from xbrl_lakehouse.integrations.ecb.errors import (
    EcbError,
    EcbNoDataError,
    EcbRequestError,
)
from xbrl_lakehouse.integrations.ecb.schemas import EcbDocument

PORTAL = "https://ecb.test/EXR"
MODIFIED = "Tue, 15 Dec 2026 14:57:03 GMT"
HEADER = "KEY,FREQ,CURRENCY,CURRENCY_DENOM,EXR_TYPE,EXR_SUFFIX,TIME_PERIOD,OBS_VALUE\n"


def rates(*, year: int, usd: str = "1.0389") -> bytes:
    return (
        HEADER + f"EXR.D.USD.EUR.SP00.A,D,USD,EUR,SP00,A,{year}-12-31,{usd}\n"
    ).encode()


class FakePortal:
    """Serves one file per year. A missing year has no rates; a value that is an
    exception is raised. A year whose Last-Modified (`modified`) matches the
    request's If-Modified-Since answers None, as the portal answers 304."""

    def __init__(self, *, years: dict[int, bytes | EcbError]) -> None:
        self.years = years
        self.modified = MODIFIED
        self.requests: list[tuple[int, str | None]] = []

    def year_url(self, *, year: int) -> str:
        return f"{PORTAL}/{year}"

    def get_year(
        self, *, year: int, if_modified_since: str | None = None
    ) -> EcbDocument | None:
        self.requests.append((year, if_modified_since))
        value = self.years.get(year)
        if value is None:
            raise EcbNoDataError(message="no rates", url=self.year_url(year=year))
        if isinstance(value, EcbError):
            raise value
        if if_modified_since == self.modified:
            return None
        return EcbDocument(
            url=self.year_url(year=year), content=value, last_modified=self.modified
        )


def run_on(*, day: datetime, suffix: str) -> IngestRun:
    return IngestRun(run_id=f"run-{suffix}", started_at=day)


def ingest(
    *, portal: FakePortal, storage: LocalStorage, run: IngestRun
) -> list[ManifestRecord]:
    service = EcbIngestionService(
        source=portal,
        storage=storage,
        run=run,
        first_year=2024,
        clock=lambda: run.started_at,
    )
    result = service.ingest()
    if result.manifest_location is None:
        return []
    return ManifestStore(storage=storage).read(path=ManifestStore.path(run=run))


def statuses(*, records: list[ManifestRecord]) -> dict[str, FileStatus]:
    return {str(r.source_url).removeprefix(f"{PORTAL}/"): r.status for r in records}


@pytest.fixture
def storage(tmp_path: Path) -> LocalStorage:
    return LocalStorage(root=tmp_path)


DEC_16 = datetime(2026, 12, 16, 9, tzinfo=UTC)


def test_each_year_lands_as_its_own_file(storage: LocalStorage) -> None:
    portal = FakePortal(years={y: rates(year=y) for y in (2024, 2025, 2026)})

    records = ingest(portal=portal, storage=storage, run=run_on(day=DEC_16, suffix="a"))

    assert storage.list_files(prefix="ecb") == [
        f"ecb/2026-12-16/run-a/exr_{y}.csv" for y in (2024, 2025, 2026)
    ]
    assert statuses(records=records) == dict.fromkeys(
        ("2024", "2025", "2026"), FileStatus.UPLOADED
    )
    assert {(r.source, r.dataset, r.entity_id) for r in records} == {
        ("ecb", "exr", "all")
    }


def test_a_final_year_is_not_asked_for_again(storage: LocalStorage) -> None:
    portal = FakePortal(years={y: rates(year=y) for y in (2024, 2025, 2026)})
    ingest(portal=portal, storage=storage, run=run_on(day=DEC_16, suffix="a"))
    portal.requests.clear()
    portal.modified = "Wed, 16 Dec 2026 14:57:03 GMT"
    portal.years[2026] = rates(year=2026, usd="1.0400")

    records = ingest(
        portal=portal,
        storage=storage,
        run=run_on(day=datetime(2026, 12, 17, 9, tzinfo=UTC), suffix="b"),
    )

    # 2024 and 2025 were fetched after they ended: only 2026 is asked for, and
    # lands again because a rate was added.
    assert portal.requests == [(2026, MODIFIED)]
    assert statuses(records=records) == {"2026": FileStatus.UPLOADED}
    assert storage.list_files(prefix="ecb/2026-12-17") == [
        "ecb/2026-12-17/run-b/exr_2026.csv"
    ]


def test_an_unchanged_year_is_recorded_without_a_new_file(
    storage: LocalStorage,
) -> None:
    portal = FakePortal(years={2026: rates(year=2026)})
    ingest(portal=portal, storage=storage, run=run_on(day=DEC_16, suffix="a"))

    later = run_on(day=datetime(2026, 12, 16, 10, tzinfo=UTC), suffix="b")
    records = ingest(portal=portal, storage=storage, run=later)

    assert statuses(records=records) == {"2026": FileStatus.UNCHANGED}
    assert storage.list_files(prefix="ecb/2026-12-16/run-b") == []
    # Modified (a new Last-Modified) but the same bytes: unchanged too.
    portal.modified = "Wed, 16 Dec 2026 15:00:00 GMT"
    last = run_on(day=datetime(2026, 12, 16, 11, tzinfo=UTC), suffix="c")
    records = ingest(portal=portal, storage=storage, run=last)
    assert statuses(records=records) == {"2026": FileStatus.UNCHANGED}
    assert storage.list_files(prefix="ecb/2026-12-16/run-c") == []


def test_a_year_copied_before_it_ended_is_asked_for_again(
    storage: LocalStorage,
) -> None:
    portal = FakePortal(years={2026: rates(year=2026)})
    ingest(portal=portal, storage=storage, run=run_on(day=DEC_16, suffix="a"))
    portal.requests.clear()

    ingest(
        portal=portal,
        storage=storage,
        run=run_on(day=datetime(2027, 1, 4, 9, tzinfo=UTC), suffix="b"),
    )

    assert (2026, MODIFIED) in portal.requests
    # 2027 has no rates in the fake yet: asked for, nothing recorded.
    assert (2027, None) in portal.requests


def test_a_failed_year_is_recorded_and_the_run_goes_on(storage: LocalStorage) -> None:
    portal = FakePortal(
        years={
            2024: EcbRequestError(message="503", url=f"{PORTAL}/2024"),
            2025: rates(year=2025),
        }
    )

    records = ingest(portal=portal, storage=storage, run=run_on(day=DEC_16, suffix="a"))

    assert statuses(records=records) == {
        "2024": FileStatus.FAILED,
        "2025": FileStatus.UPLOADED,
    }
    failed = next(r for r in records if r.status is FileStatus.FAILED)
    assert failed.error == "EcbRequestError: 503"


def test_a_year_with_no_rates_is_skipped_without_a_record(
    storage: LocalStorage,
) -> None:
    records = ingest(
        portal=FakePortal(years={}),
        storage=storage,
        run=run_on(day=DEC_16, suffix="a"),
    )

    assert records == []
    assert storage.list_files(prefix="") == []


def test_is_final_needs_a_copy_from_after_the_year() -> None:
    def fetched(*, at: datetime) -> ManifestRecord:
        return ManifestRecord(
            ingest_run_id="r",
            source="ecb",
            dataset="exr",
            entity_id="all",
            source_url=f"{PORTAL}/2025",
            path="/x",
            sha256="0" * 64,
            size_bytes=1,
            last_modified=None,
            fetched_at=at,
            status=FileStatus.UPLOADED,
        )

    new_year = datetime(2026, 1, 1, 0, 5, tzinfo=UTC)
    new_years_eve = datetime(2025, 12, 31, 23, 55, tzinfo=UTC)
    assert EcbIngestionService.is_final(year=2025, earlier=fetched(at=new_year))
    assert not EcbIngestionService.is_final(
        year=2025, earlier=fetched(at=new_years_eve)
    )
    assert not EcbIngestionService.is_final(year=2025, earlier=None)


class StoppedPortal(FakePortal):
    """Stopped (SIGTERM, as IngestCli turns it into SystemExit) at 2025."""

    def get_year(
        self, *, year: int, if_modified_since: str | None = None
    ) -> EcbDocument | None:
        if year == 2025:
            raise SystemExit(143)
        return super().get_year(year=year, if_modified_since=if_modified_since)


def test_a_stopped_run_still_writes_the_manifest_of_its_uploads(
    storage: LocalStorage,
) -> None:
    run = run_on(day=DEC_16, suffix="a")
    service = EcbIngestionService(
        source=StoppedPortal(years={2024: rates(year=2024)}),
        storage=storage,
        run=run,
        first_year=2024,
        clock=lambda: run.started_at,
    )

    with pytest.raises(SystemExit):
        service.ingest()

    records = ManifestStore(storage=storage).read(path=ManifestStore.path(run=run))
    assert statuses(records=records) == {"2024": FileStatus.UPLOADED}
