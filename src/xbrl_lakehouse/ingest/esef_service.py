import logging
from collections import defaultdict
from collections.abc import Callable, Collection, Iterable
from datetime import UTC, datetime

from xbrl_lakehouse.common.landing import LandingLayout
from xbrl_lakehouse.common.schemas import EsefCompany, EsefDataset, Source
from xbrl_lakehouse.ingest.protocols import EsefSource, Storage
from xbrl_lakehouse.ingest.recorder import RunRecorder
from xbrl_lakehouse.ingest.schemas import (
    FileStatus,
    IngestResult,
    IngestRun,
    ManifestRecord,
)
from xbrl_lakehouse.integrations.xbrl_filings.errors import (
    XbrlFilingsError,
    XbrlFilingsNotFoundError,
)
from xbrl_lakehouse.integrations.xbrl_filings.schemas import (
    IndexFiling,
    XbrlFilingsDocument,
)
from xbrl_lakehouse.integrations.xbrl_filings.service import XbrlFilingsService

logger = logging.getLogger(__name__)


class EsefIngestionService:
    """Downloads the ESEF annual reports of the universe's EU companies from
    filings.xbrl.org (ADR 13).

    1. Each yearly index file, from first_year to the run's year, asked for only
       if it changed since its last upload; an unchanged one is read back from
       storage. A year with no index file yet is skipped.
    2. From the index, the filings of each company whose period ends on its
       fiscal year end: its annual reports, not its interim ones.
    3. For each company and period, one copy of the report is kept. A report can
       be published in more than one language, or in more than one country,
       each as its own filing. The copy kept earlier stays kept; otherwise the
       English one, then one with a publication date, then the one with the
       fewest validation errors, then the lowest filing ID. The other copies are
       recorded as skipped, so later runs ask for them only if they changed.

    Files land at esef/{ingest_date}/{ingest_run_id}/index_filings-{year}.json and
    .../xbrl_json_{filing_id}.json, recorded in the run's manifest. As for EDGAR,
    a failed download is recorded and the run moves on; a storage error stops it,
    after the manifest is written.
    """

    SOURCE = Source.ESEF.value
    ALL_ENTITIES = LandingLayout.ALL_ENTITIES

    def __init__(
        self,
        *,
        source: EsefSource,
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

    def ingest(self, *, companies: Iterable[EsefCompany]) -> IngestResult:
        self._latest = self._recorder.start(
            statuses={FileStatus.UPLOADED, FileStatus.UNCHANGED, FileStatus.SKIPPED}
        )
        by_lei = {c.lei: c for c in companies}
        try:
            for year in range(self._first_year, self._run.started_at.year + 1):
                reports: dict[tuple[str, str], list[IndexFiling]] = defaultdict(list)
                for filing in self._index(year=year, leis=by_lei.keys()):
                    company = by_lei.get(filing.lei)
                    if (
                        company is not None
                        and filing.json_url is not None
                        and filing.period_end.strftime("%m-%d")
                        == company.fiscal_year_end
                    ):
                        key = (filing.lei, filing.period_end.isoformat())
                        reports[key].append(filing)
                for (lei, _), copies in sorted(reports.items()):
                    self._report(
                        company=by_lei[lei],
                        copies=sorted(copies, key=lambda f: f.filing_id),
                    )
        except BaseException as exc:
            self._recorder.finish_stopped(exc=exc)
            raise
        return self._recorder.finish()

    def _index(self, *, year: int, leis: Collection[str]) -> list[IndexFiling]:
        """The filings of a year's index file by the entities with these LEIs;
        none if it has none or failed."""
        url = self._source.index_url(year=year)
        earlier = self._latest.get(url)
        try:
            document = self._source.get_index(
                year=year,
                if_modified_since=earlier.last_modified if earlier else None,
            )
        except XbrlFilingsNotFoundError:
            logger.info("index %d: no filings yet", year)
            return []
        except XbrlFilingsError as exc:
            self._fail(entity_id=self.ALL_ENTITIES, dataset=EsefDataset.INDEX, exc=exc)
            return []
        if document is None:
            if earlier is None:
                raise RuntimeError(f"index {year}: not modified, but never downloaded")
            record = self._recorder.again(record=earlier, status=FileStatus.UNCHANGED)
            document = XbrlFilingsDocument(
                url=url,
                content=self._recorder.read_upload(url=url),
                last_modified=earlier.last_modified,
            )
        else:
            record = self._store(
                entity_id=self.ALL_ENTITIES,
                dataset=EsefDataset.INDEX,
                filename=f"filings-{year}.json",
                document=document,
                keep=True,
            )
        self._recorder.add(record=record, label=f"index {year}")
        try:
            return XbrlFilingsService.index_filings(document=document, leis=leis)
        except XbrlFilingsError as exc:
            self._fail(entity_id=self.ALL_ENTITIES, dataset=EsefDataset.INDEX, exc=exc)
            return []

    def _report(self, *, company: EsefCompany, copies: list[IndexFiling]) -> None:
        """Download the copies of one annual report and keep one (see the class)."""
        urls = {
            c.filing_id: self._source.file_url(path=str(c.json_url)) for c in copies
        }
        earlier = {c.filing_id: self._latest.get(urls[c.filing_id]) for c in copies}
        kept_before = next(
            (
                c
                for c in copies
                if (e := earlier[c.filing_id]) is not None
                and e.status in (FileStatus.UPLOADED, FileStatus.UNCHANGED)
            ),
            None,
        )
        fetched: dict[str, XbrlFilingsDocument | None] = {}
        for copy in copies:
            e = earlier[copy.filing_id]
            try:
                fetched[copy.filing_id] = self._source.get_file(
                    path=str(copy.json_url),
                    if_modified_since=e.last_modified if e else None,
                )
            except XbrlFilingsError as exc:
                self._fail(
                    entity_id=company.lei, dataset=EsefDataset.XBRL_JSON, exc=exc
                )

        # A copy kept before stays kept, even when it failed this time: a passing
        # error must not switch copies.
        kept = kept_before
        if kept is None:
            kept = self._choose(
                company=company,
                fresh=[
                    (c, d)
                    for c in copies
                    if (d := fetched.get(c.filing_id)) is not None
                ],
            )
        for copy in copies:
            if copy.filing_id not in fetched:
                continue
            document = fetched[copy.filing_id]
            e = earlier[copy.filing_id]
            if kept is not None and copy.filing_id == kept.filing_id:
                if document is None:
                    assert e is not None
                    record = self._recorder.again(record=e, status=FileStatus.UNCHANGED)
                else:
                    record = self._store(
                        entity_id=company.lei,
                        dataset=EsefDataset.XBRL_JSON,
                        filename=f"{copy.filing_id}.json",
                        document=document,
                        keep=True,
                    )
            elif document is None:
                assert e is not None
                record = self._recorder.again(record=e, status=FileStatus.SKIPPED)
            else:
                record = self._store(
                    entity_id=company.lei,
                    dataset=EsefDataset.XBRL_JSON,
                    filename=f"{copy.filing_id}.json",
                    document=document,
                    keep=False,
                )
            self._recorder.add(
                record=record, label=f"{company.ticker} {copy.filing_id}"
            )

    @staticmethod
    def _choose(
        *,
        company: EsefCompany,
        fresh: list[tuple[IndexFiling, XbrlFilingsDocument]],
    ) -> IndexFiling | None:
        """The copy to keep among freshly downloaded ones (see the class)."""
        copies = [copy for copy, _ in fresh]
        if len(copies) <= 1:
            return copies[0] if copies else None
        languages: dict[str, str | None] = {}
        for copy, document in fresh:
            try:
                languages[copy.filing_id] = XbrlFilingsService.report_language(
                    document=document
                )
            except XbrlFilingsError as exc:
                logger.warning("%s %s: %s", company.ticker, copy.filing_id, exc)
                languages[copy.filing_id] = None
        kept = min(
            copies,
            key=lambda c: (
                not XbrlFilingsService.is_english(language=languages[c.filing_id]),
                c.published is None,
                c.error_count,
                c.filing_id,
            ),
        )
        if not XbrlFilingsService.is_english(language=languages[kept.filing_id]):
            logger.warning(
                "%s %s: no English copy; kept %s (%s)",
                company.ticker,
                kept.period_end,
                kept.filing_id,
                languages[kept.filing_id],
            )
        return kept

    def _store(
        self,
        *,
        entity_id: str,
        dataset: EsefDataset,
        filename: str,
        document: XbrlFilingsDocument,
        keep: bool,
    ) -> ManifestRecord:
        return self._recorder.store(
            entity_id=entity_id,
            dataset=dataset,
            filename=filename,
            url=document.url,
            content=document.content,
            last_modified=document.last_modified,
            keep=keep,
        )

    def _fail(
        self, *, entity_id: str, dataset: EsefDataset, exc: XbrlFilingsError
    ) -> None:
        self._recorder.fail(entity_id=entity_id, dataset=dataset, url=exc.url, exc=exc)
