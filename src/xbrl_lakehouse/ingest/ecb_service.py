import logging
from collections.abc import Callable
from datetime import UTC, date, datetime

from xbrl_lakehouse.common.landing import LandingLayout
from xbrl_lakehouse.common.schemas import EcbDataset, Source
from xbrl_lakehouse.ingest.protocols import EcbSource, Storage
from xbrl_lakehouse.ingest.recorder import RunRecorder
from xbrl_lakehouse.ingest.schemas import (
    FileStatus,
    IngestResult,
    IngestRun,
    ManifestRecord,
)
from xbrl_lakehouse.integrations.ecb.errors import EcbError, EcbNoDataError

logger = logging.getLogger(__name__)


class EcbIngestionService:
    """Downloads the ECB's euro reference rates, one file per calendar year
    (ADR 15).

    Each year from first_year to the run's year is asked for unless it is final:
    a copy of it was fetched after the year ended, so it holds every rate the
    year will have. The current year changes every working day, so it lands
    again each day it has a new rate. A year with no rates yet is skipped.

    Files land at ecb/{ingest_date}/{ingest_run_id}/exr_{year}.csv, recorded in
    the run's manifest with entity_id "all". A failed download is recorded and
    the run moves on; a storage error stops it, after the manifest is written.
    """

    SOURCE = Source.ECB.value
    ALL_ENTITIES = LandingLayout.ALL_ENTITIES

    def __init__(
        self,
        *,
        source: EcbSource,
        storage: Storage,
        run: IngestRun,
        first_year: int,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._source = source
        self._run = run
        self._first_year = first_year
        self._recorder = RunRecorder(
            source=self.SOURCE, storage=storage, run=run, clock=clock
        )
        self._latest: dict[str, ManifestRecord] = {}

    @property
    def result(self) -> IngestResult:
        """The run so far: complete after ingest returns, partial if it raised."""
        return self._recorder.result

    def ingest(self) -> IngestResult:
        self._latest = self._recorder.start(
            statuses={FileStatus.UPLOADED, FileStatus.UNCHANGED}
        )
        try:
            for year in range(self._first_year, self._run.started_at.year + 1):
                self._year(year=year)
        except BaseException as exc:
            self._recorder.finish_stopped(exc=exc)
            raise
        return self._recorder.finish()

    @staticmethod
    def is_final(*, year: int, earlier: ManifestRecord | None) -> bool:
        """Whether an earlier copy was fetched after the year ended. The ECB
        publishes each day's rates that afternoon, so a copy fetched on 1 January
        (UTC) or later holds 31 December's."""
        return earlier is not None and earlier.fetched_at.date() > date(year, 12, 31)

    def _year(self, *, year: int) -> None:
        url = self._source.year_url(year=year)
        earlier = self._latest.get(url)
        if self.is_final(year=year, earlier=earlier):
            logger.debug("exr %d: final, not asked for again", year)
            return
        try:
            document = self._source.get_year(
                year=year,
                if_modified_since=earlier.last_modified if earlier else None,
            )
        except EcbNoDataError:
            logger.info("exr %d: no rates yet", year)
            return
        except EcbError as exc:
            self._recorder.fail(
                entity_id=self.ALL_ENTITIES, dataset=EcbDataset.EXR, url=url, exc=exc
            )
            return
        if document is None:
            if earlier is None:
                raise RuntimeError(f"exr {year}: not modified, but never downloaded")
            record = self._recorder.again(record=earlier, status=FileStatus.UNCHANGED)
        else:
            record = self._recorder.store(
                entity_id=self.ALL_ENTITIES,
                dataset=EcbDataset.EXR,
                filename=f"{year}.csv",
                url=document.url,
                content=document.content,
                last_modified=document.last_modified,
                keep=True,
            )
        self._recorder.add(record=record, label=f"exr {year}")
