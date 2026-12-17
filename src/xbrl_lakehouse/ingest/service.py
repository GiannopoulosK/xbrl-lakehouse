import hashlib
import logging
from collections.abc import Callable, Iterable, Sequence
from datetime import UTC, datetime
from functools import partial

from xbrl_lakehouse.common.landing import LandingLayout
from xbrl_lakehouse.common.schemas import EdgarCompany, EdgarDataset, Source
from xbrl_lakehouse.ingest.manifest import ManifestStore
from xbrl_lakehouse.ingest.protocols import EdgarSource, Storage
from xbrl_lakehouse.ingest.schemas import (
    FileStatus,
    IngestResult,
    IngestRun,
    ManifestRecord,
)
from xbrl_lakehouse.integrations.sec.errors import SecAccessDeniedError, SecError
from xbrl_lakehouse.integrations.sec.schemas import SecDocument
from xbrl_lakehouse.integrations.sec.service import SecService

logger = logging.getLogger(__name__)


class EdgarIngestionService:
    """Downloads submissions, their history files and Company Facts for one run,
    and the Financial Statement Data Sets quarters a company lists (ADR 12).

    Files land at edgar/{ingest_date}/{ingest_run_id}/{dataset}_{name}.json (a
    data sets quarter as fsds_{quarter}.zip) and the run's manifest at
    manifests/{ingest_date}/{ingest_run_id}.jsonl (ADR 3).
    A failed download is recorded in the manifest with status failed, and the run
    moves on to the next file. Two kinds of error stop the run: a 403, because
    every later request would be refused too, and any storage error, because the
    files could not be kept. The manifest is written even then, so uploaded files
    are never left unrecorded; if that write fails too, the original error is
    raised with a note saying so.
    """

    SOURCE = Source.EDGAR.value

    def __init__(
        self,
        *,
        source: EdgarSource,
        storage: Storage,
        run: IngestRun,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._source = source
        self._storage = storage
        self._run = run
        self._clock = clock
        self._manifests = ManifestStore(storage=storage)
        self._latest: dict[str, ManifestRecord] = {}
        # Data sets quarters this run has tried: one ZIP serves every company.
        self._quarters: set[str] = set()
        self._result = IngestResult(run=run)

    @staticmethod
    def file_path(*, run: IngestRun, dataset: str, filename: str) -> str:
        return LandingLayout.file_path(
            source=EdgarIngestionService.SOURCE,
            ingest_date=run.ingest_date,
            run_id=run.run_id,
            dataset=dataset,
            name=filename,
        )

    @property
    def result(self) -> IngestResult:
        """The run so far: complete after ingest returns, partial if it raised."""
        return self._result

    def ingest(
        self, *, companies: Sequence[EdgarCompany], limit: int | None = None
    ) -> IngestResult:
        """Downloads the companies, or only the `limit` of them that have waited
        longest: those never downloaded first, then the oldest downloads. Repeated
        runs so add new companies in batches, and then keep all of them fresh."""
        earlier = self._manifests.read_all()
        self._latest = {
            url: record
            for url, record in ManifestStore.latest_of(
                records=earlier, statuses={FileStatus.UPLOADED}
            ).items()
            if record.sha256 is not None
        }
        if limit is not None:
            companies = self._longest_waiting(
                companies=companies, earlier=earlier, limit=limit
            )
        try:
            for company in companies:
                self._ingest_company(company=company)
        except BaseException as exc:
            try:
                self._write_manifest()
            except Exception as manifest_exc:
                # Keep the error that stopped the run; say what else went wrong.
                exc.add_note(
                    f"The manifest for run {self._run.run_id} could not be written "
                    f"either ({manifest_exc!r}): {self._result.count(status=FileStatus.UPLOADED)}"
                    " uploaded files have no manifest record."
                )
            raise
        self._write_manifest()
        return self._result

    @staticmethod
    def _longest_waiting(
        *,
        companies: Sequence[EdgarCompany],
        earlier: Iterable[ManifestRecord],
        limit: int,
    ) -> list[EdgarCompany]:
        """By the last time Company Facts, a company's last file, arrived. A company
        whose downloads only ever failed comes after those never tried, so that it
        cannot hold up a batch. Otherwise in the order given."""
        never = datetime.min.replace(tzinfo=UTC)
        arrived: dict[str, datetime] = {}
        tried: dict[str, datetime] = {}
        for record in earlier:
            if record.dataset == EdgarDataset.COMPANYFACTS:
                times = [tried]
                if record.status is not FileStatus.FAILED:
                    times.append(arrived)
                for latest in times:
                    latest[record.entity_id] = max(
                        record.fetched_at, latest.get(record.entity_id, never)
                    )

        def waiting(company: EdgarCompany, /) -> tuple[datetime, datetime]:
            """Positional only: sorted calls it with the company."""
            cik = SecService.format_cik(cik=company.cik)
            return arrived.get(cik, never), tried.get(cik, never)

        chosen = sorted(companies, key=waiting)[:limit]
        new = sum(waiting(c)[0] == never for c in companies)
        logger.info(
            "%d of %d companies not downloaded yet; this run takes %d",
            new,
            len(companies),
            len(chosen),
        )
        return chosen

    def _ingest_company(self, *, company: EdgarCompany) -> None:
        cik = SecService.format_cik(cik=company.cik)
        submissions = self._fetch(
            company=company,
            dataset=EdgarDataset.SUBMISSIONS,
            filename=f"CIK{cik}.json",
            fetch=partial(self._source.get_submissions, cik=company.cik),
        )
        if submissions is not None:
            for name in self._history_files(company=company, submissions=submissions):
                self._fetch(
                    company=company,
                    dataset=EdgarDataset.SUBMISSIONS_HISTORY,
                    filename=name,
                    fetch=partial(self._source.get_submissions_history_file, name=name),
                )
        self._fetch(
            company=company,
            dataset=EdgarDataset.COMPANYFACTS,
            filename=f"CIK{cik}.json",
            fetch=partial(self._source.get_company_facts, cik=company.cik),
        )
        for quarter in company.fsds_quarters:
            if quarter not in self._quarters:
                self._quarters.add(quarter)
                self._fetch_financial_statements(company=company, quarter=quarter)

    def _fetch_financial_statements(
        self, *, company: EdgarCompany, quarter: str
    ) -> None:
        """A data sets quarter, asked for only if changed since its last upload.
        An unchanged one is recorded with that upload's hash and size."""
        earlier = next(
            (
                r
                for r in self._latest.values()
                if r.dataset == EdgarDataset.FSDS
                and r.path is not None
                and r.path.endswith(f"/{EdgarDataset.FSDS}_{quarter}.zip")
            ),
            None,
        )
        try:
            document = self._source.get_financial_statements(
                quarter=quarter,
                if_modified_since=earlier.last_modified if earlier else None,
            )
        except SecError as exc:
            self._fail(company=company, dataset=EdgarDataset.FSDS, exc=exc)
            if isinstance(exc, SecAccessDeniedError):
                raise
            return
        if document is None:
            if earlier is None:
                raise RuntimeError(f"{quarter}: not modified, but never downloaded")
            record = earlier.model_copy(
                update={
                    "ingest_run_id": self._run.run_id,
                    "path": None,
                    "fetched_at": self._clock(),
                    "status": FileStatus.UNCHANGED,
                }
            )
        else:
            record = self._store(
                company=company,
                dataset=EdgarDataset.FSDS,
                filename=f"{quarter}.zip",
                document=document,
            )
        self._log(company=company, record=record, filename=f"{quarter}.zip")
        self._result.records.append(record)

    def _history_files(
        self, *, company: EdgarCompany, submissions: SecDocument
    ) -> list[str]:
        """The history files a submissions document lists. A document that cannot
        be read is kept as uploaded, and also recorded as failed: its history files
        are unknown. The next readable download of it clears the failure."""
        try:
            return SecService.submissions_history_files(document=submissions)
        except SecError as exc:
            self._fail(company=company, dataset=EdgarDataset.SUBMISSIONS, exc=exc)
            return []

    def _fetch(
        self,
        *,
        company: EdgarCompany,
        dataset: EdgarDataset,
        filename: str,
        fetch: Callable[[], SecDocument],
    ) -> SecDocument | None:
        try:
            document = fetch()
        except SecError as exc:
            self._fail(company=company, dataset=dataset, exc=exc)
            if isinstance(exc, SecAccessDeniedError):
                raise
            return None
        record = self._store(
            company=company, dataset=dataset, filename=filename, document=document
        )
        self._result.records.append(record)
        self._log(company=company, record=record, filename=filename)
        return document

    @staticmethod
    def _log(*, company: EdgarCompany, record: ManifestRecord, filename: str) -> None:
        logger.info(
            "%s %s %s: %s (%d bytes)",
            company.ticker,
            record.dataset,
            filename,
            record.status,
            record.size_bytes,
        )

    def _fail(
        self, *, company: EdgarCompany, dataset: EdgarDataset, exc: SecError
    ) -> None:
        """Log the error, count it, and record it in the manifest as failed."""
        logger.error("%s %s: %s", company.ticker, dataset, exc)
        self._result.failures.append(f"{company.ticker} {dataset}: {exc}")
        self._result.records.append(
            ManifestRecord(
                ingest_run_id=self._run.run_id,
                source=self.SOURCE,
                dataset=dataset,
                entity_id=SecService.format_cik(cik=company.cik),
                source_url=exc.url,
                path=None,
                sha256=None,
                size_bytes=None,
                last_modified=None,
                fetched_at=self._clock(),
                status=FileStatus.FAILED,
                error=f"{type(exc).__name__}: {exc}",
            )
        )

    def _store(
        self,
        *,
        company: EdgarCompany,
        dataset: EdgarDataset,
        filename: str,
        document: SecDocument,
    ) -> ManifestRecord:
        sha256 = hashlib.sha256(document.content).hexdigest()
        path: str | None = None
        status = FileStatus.UNCHANGED
        latest = self._latest.get(document.url)
        if latest is None or latest.sha256 != sha256:
            relative = self.file_path(run=self._run, dataset=dataset, filename=filename)
            self._storage.write(path=relative, data=document.content)
            path = self._storage.location(path=relative)
            status = FileStatus.UPLOADED
        record = ManifestRecord(
            ingest_run_id=self._run.run_id,
            source=self.SOURCE,
            dataset=dataset,
            entity_id=SecService.format_cik(cik=company.cik),
            source_url=document.url,
            path=path,
            sha256=sha256,
            size_bytes=len(document.content),
            last_modified=document.last_modified,
            fetched_at=self._clock(),
            status=status,
        )
        if status is FileStatus.UPLOADED:
            self._latest[document.url] = record
        return record

    def _write_manifest(self) -> None:
        if not self._result.records:
            return
        self._result.manifest_location = self._manifests.write(
            run=self._run, records=self._result.records
        )
