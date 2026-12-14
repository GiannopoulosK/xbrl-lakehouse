import hashlib
import logging
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from functools import partial

from xbrl_lakehouse.common.schemas import Company
from xbrl_lakehouse.ingest.protocols import EdgarSource, Storage
from xbrl_lakehouse.ingest.schemas import (
    EdgarDataset,
    FileStatus,
    IngestResult,
    IngestRun,
    ManifestRecord,
)
from xbrl_lakehouse.integrations.sec.client import SecClient
from xbrl_lakehouse.integrations.sec.errors import SecAccessDeniedError, SecError
from xbrl_lakehouse.integrations.sec.schemas import SecDocument
from xbrl_lakehouse.integrations.sec.service import SecService

logger = logging.getLogger(__name__)


class EdgarIngestionService:
    """Downloads submissions, their history files and Company Facts for one run.

    Files land at edgar/{ingest_date}/{ingest_run_id}/{dataset}_{name}.json and the
    run's manifest at manifests/{ingest_date}/{ingest_run_id}.jsonl (ADR 3).
    A failed download is recorded and the run moves on to the next file. A 403
    stops the run, because every later request would be refused too. The manifest
    is written even when the run stops early, so uploaded files are never left
    unrecorded.
    """

    SOURCE = "edgar"
    MANIFEST_DIR = "manifests"

    def __init__(
        self,
        source: EdgarSource,
        storage: Storage,
        run: IngestRun,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._source = source
        self._storage = storage
        self._run = run
        self._clock = clock
        self._latest: dict[str, str] = {}
        self._result = IngestResult(run=run)

    @staticmethod
    def manifest_path(run: IngestRun) -> str:
        return (
            f"{EdgarIngestionService.MANIFEST_DIR}/{run.ingest_date}/{run.run_id}.jsonl"
        )

    @staticmethod
    def file_path(run: IngestRun, dataset: str, filename: str) -> str:
        source = EdgarIngestionService.SOURCE
        return f"{source}/{run.ingest_date}/{run.run_id}/{dataset}_{filename}"

    @staticmethod
    def load_latest_hashes(storage: Storage) -> dict[str, str]:
        """The SHA-256 of the most recent upload from each source URL, from all manifests."""
        latest: dict[str, tuple[datetime, str]] = {}
        for path in storage.list_files(EdgarIngestionService.MANIFEST_DIR):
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

    def ingest(self, companies: Iterable[Company]) -> IngestResult:
        self._latest = self.load_latest_hashes(self._storage)
        try:
            for company in companies:
                self._ingest_company(company)
        finally:
            self._write_manifest()
        return self._result

    def _ingest_company(self, company: Company) -> None:
        cik = SecClient.format_cik(company.cik)
        submissions = self._fetch(
            company,
            EdgarDataset.SUBMISSIONS,
            f"CIK{cik}.json",
            partial(self._source.get_submissions, company.cik),
        )
        if submissions is not None:
            for name in self._history_files(company, submissions):
                self._fetch(
                    company,
                    EdgarDataset.SUBMISSIONS_HISTORY,
                    name,
                    partial(self._source.get_submissions_file, name),
                )
        self._fetch(
            company,
            EdgarDataset.COMPANYFACTS,
            f"CIK{cik}.json",
            partial(self._source.get_company_facts, company.cik),
        )

    def _history_files(self, company: Company, submissions: SecDocument) -> list[str]:
        try:
            return SecService.submissions_history_files(submissions)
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
        self._result.records.append(record)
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
        self._result.failures.append(f"{company.ticker} {dataset}: {exc}")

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
            relative = self.file_path(self._run, dataset, filename)
            self._storage.write(relative, document.content)
            path = self._storage.location(relative)
            status = FileStatus.UPLOADED
            self._latest[document.url] = sha256
        return ManifestRecord(
            ingest_run_id=self._run.run_id,
            source=self.SOURCE,
            dataset=dataset,
            entity_id=SecClient.format_cik(company.cik),
            source_url=document.url,
            path=path,
            sha256=sha256,
            size_bytes=len(document.content),
            last_modified=document.last_modified,
            fetched_at=self._clock(),
            status=status,
        )

    def _write_manifest(self) -> None:
        if not self._result.records:
            return
        body = "".join(r.model_dump_json() + "\n" for r in self._result.records)
        path = self.manifest_path(self._run)
        self._storage.write(path, body.encode("utf-8"))
        self._result.manifest_location = self._storage.location(path)
