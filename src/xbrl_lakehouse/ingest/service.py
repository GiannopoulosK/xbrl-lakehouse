import hashlib
import logging
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from functools import partial
from typing import Protocol

from xbrl_lakehouse.common.schemas import Company
from xbrl_lakehouse.ingest.schemas import (
    EdgarDataset,
    FileStatus,
    IngestResult,
    IngestRun,
    ManifestRecord,
)
from xbrl_lakehouse.ingest.storage import Storage
from xbrl_lakehouse.integrations.sec.client import format_cik
from xbrl_lakehouse.integrations.sec.errors import SecAccessDeniedError, SecError
from xbrl_lakehouse.integrations.sec.schemas import SecDocument
from xbrl_lakehouse.integrations.sec.service import submissions_history_files

logger = logging.getLogger(__name__)

EDGAR = "edgar"
MANIFEST_DIR = "manifests"


class EdgarSource(Protocol):
    def get_submissions(self, cik: int) -> SecDocument: ...

    def get_submissions_file(self, name: str) -> SecDocument: ...

    def get_company_facts(self, cik: int) -> SecDocument: ...


def manifest_path(run: IngestRun) -> str:
    return f"{MANIFEST_DIR}/{run.ingest_date}/{run.run_id}.jsonl"


def file_path(run: IngestRun, source: str, dataset: str, filename: str) -> str:
    return f"{source}/{run.ingest_date}/{run.run_id}/{dataset}_{filename}"


def load_latest_hashes(storage: Storage) -> dict[str, str]:
    """The SHA-256 of the most recent upload from each source URL, from all manifests."""
    latest: dict[str, tuple[datetime, str]] = {}
    for path in storage.list_files(MANIFEST_DIR):
        if not path.endswith(".jsonl"):
            continue
        for line in storage.read(path).decode("utf-8").splitlines():
            if not line.strip():
                continue
            record = ManifestRecord.model_validate_json(line)
            if record.status is not FileStatus.UPLOADED:
                continue
            seen = latest.get(record.source_url)
            if seen is None or record.fetched_at > seen[0]:
                latest[record.source_url] = (record.fetched_at, record.sha256)
    return {url: sha256 for url, (_, sha256) in latest.items()}


def ingest_edgar(
    source: EdgarSource,
    storage: Storage,
    companies: Iterable[Company],
    run: IngestRun,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> IngestResult:
    """Download submissions, their history files and Company Facts for each company.

    Files land at edgar/{ingest_date}/{ingest_run_id}/{dataset}_{name}.json and the
    run's manifest at manifests/{ingest_date}/{ingest_run_id}.jsonl (ADR 3).
    A failed download is recorded and the run moves on to the next file. A 403
    stops the run, because every later request would be refused too. The manifest
    is written even when the run stops early, so uploaded files are never
    left unrecorded.
    """
    downloader = _Downloader(storage, run, load_latest_hashes(storage), clock)
    try:
        for company in companies:
            downloader.ingest_company(source, company)
    finally:
        result = downloader.result
        if result.records:
            body = "".join(r.model_dump_json() + "\n" for r in result.records)
            storage.write(manifest_path(run), body.encode("utf-8"))
            result.manifest_location = storage.location(manifest_path(run))
    return result


class _Downloader:
    def __init__(
        self,
        storage: Storage,
        run: IngestRun,
        latest: dict[str, str],
        clock: Callable[[], datetime],
    ) -> None:
        self._storage = storage
        self._run = run
        self._latest = latest
        self._clock = clock
        self.result = IngestResult(run=run)

    def ingest_company(self, source: EdgarSource, company: Company) -> None:
        cik = format_cik(company.cik)
        submissions = self._fetch(
            company,
            EdgarDataset.SUBMISSIONS,
            f"CIK{cik}.json",
            partial(source.get_submissions, company.cik),
        )
        if submissions is not None:
            for name in self._history_files(company, submissions):
                self._fetch(
                    company,
                    EdgarDataset.SUBMISSIONS_HISTORY,
                    name,
                    partial(source.get_submissions_file, name),
                )
        self._fetch(
            company,
            EdgarDataset.COMPANYFACTS,
            f"CIK{cik}.json",
            partial(source.get_company_facts, company.cik),
        )

    def _history_files(self, company: Company, submissions: SecDocument) -> list[str]:
        try:
            return submissions_history_files(submissions)
        except SecError as exc:
            self._fail(company, EdgarDataset.SUBMISSIONS_HISTORY, exc)
            return []

    def _fetch(
        self,
        company: Company,
        dataset: EdgarDataset,
        filename: str,
        fetch: Callable[[], SecDocument],
    ) -> SecDocument | None:
        try:
            document = fetch()
        except SecAccessDeniedError:
            raise
        except SecError as exc:
            self._fail(company, dataset, exc)
            return None
        record = self._store(company, dataset, filename, document)
        self.result.records.append(record)
        logger.info(
            "%s %s %s: %s (%d bytes)",
            company.ticker,
            dataset,
            filename,
            record.status,
            record.size_bytes,
        )
        return document

    def _fail(self, company: Company, dataset: EdgarDataset, exc: SecError) -> None:
        logger.error("%s %s: %s", company.ticker, dataset, exc)
        self.result.failures.append(f"{company.ticker} {dataset}: {exc}")

    def _store(
        self,
        company: Company,
        dataset: EdgarDataset,
        filename: str,
        document: SecDocument,
    ) -> ManifestRecord:
        sha256 = hashlib.sha256(document.content).hexdigest()
        path: str | None = None
        status = FileStatus.UNCHANGED
        if self._latest.get(document.url) != sha256:
            relative = file_path(self._run, EDGAR, dataset, filename)
            self._storage.write(relative, document.content)
            path = self._storage.location(relative)
            status = FileStatus.UPLOADED
            self._latest[document.url] = sha256
        return ManifestRecord(
            ingest_run_id=self._run.run_id,
            source=EDGAR,
            dataset=dataset,
            entity_id=format_cik(company.cik),
            source_url=document.url,
            path=path,
            sha256=sha256,
            size_bytes=len(document.content),
            last_modified=document.last_modified,
            fetched_at=self._clock(),
            status=status,
        )
