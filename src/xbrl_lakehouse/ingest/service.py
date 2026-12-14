import hashlib
import logging
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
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

logger = logging.getLogger(__name__)

EDGAR = "edgar"
MANIFEST_DIR = "manifests"

ManifestKey = tuple[str, str, str]  # (source, dataset, entity_id)


class EdgarSource(Protocol):
    def get_submissions(self, cik: int) -> SecDocument: ...

    def get_company_facts(self, cik: int) -> SecDocument: ...


def manifest_path(run: IngestRun) -> str:
    return f"{MANIFEST_DIR}/{run.ingest_date}/{run.run_id}.jsonl"


def file_path(run: IngestRun, source: str, dataset: str, filename: str) -> str:
    return f"{source}/{run.ingest_date}/{run.run_id}/{dataset}_{filename}"


def load_latest_hashes(storage: Storage) -> dict[ManifestKey, str]:
    """The SHA-256 of the most recent upload of each file, from all past manifests."""
    latest: dict[ManifestKey, tuple[datetime, str]] = {}
    for path in storage.list_files(MANIFEST_DIR):
        if not path.endswith(".jsonl"):
            continue
        for line in storage.read(path).decode("utf-8").splitlines():
            if not line.strip():
                continue
            record = ManifestRecord.model_validate_json(line)
            if record.status is not FileStatus.UPLOADED:
                continue
            key = (record.source, record.dataset, record.entity_id)
            seen = latest.get(key)
            if seen is None or record.fetched_at > seen[0]:
                latest[key] = (record.fetched_at, record.sha256)
    return {key: sha256 for key, (_, sha256) in latest.items()}


def ingest_edgar(
    source: EdgarSource,
    storage: Storage,
    companies: Iterable[Company],
    run: IngestRun,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> IngestResult:
    """Download submissions and Company Facts for each company.

    Files land at edgar/{ingest_date}/{ingest_run_id}/{dataset}_CIK{cik}.json and
    the run's manifest at manifests/{ingest_date}/{ingest_run_id}.jsonl (ADR 3).
    A failed download is recorded and the run moves on to the next file. A 403
    stops the run, because every later request would be refused too. The manifest
    is written even when the run stops early, so uploaded files are never
    left unrecorded.
    """
    latest = load_latest_hashes(storage)
    result = IngestResult(run=run)
    try:
        for company in companies:
            fetchers = {
                EdgarDataset.SUBMISSIONS: source.get_submissions,
                EdgarDataset.COMPANYFACTS: source.get_company_facts,
            }
            for dataset, fetch in fetchers.items():
                try:
                    document = fetch(company.cik)
                except SecAccessDeniedError:
                    raise
                except SecError as exc:
                    logger.error("%s %s: %s", company.ticker, dataset, exc)
                    result.failures.append(f"{company.ticker} {dataset}: {exc}")
                    continue
                record = _store(
                    storage, run, company, dataset, document, latest, clock()
                )
                latest[(record.source, record.dataset, record.entity_id)] = (
                    record.sha256
                )
                result.records.append(record)
                logger.info(
                    "%s %s: %s (%d bytes)",
                    company.ticker,
                    dataset,
                    record.status,
                    record.size_bytes,
                )
    finally:
        if result.records:
            body = "".join(r.model_dump_json() + "\n" for r in result.records)
            storage.write(manifest_path(run), body.encode("utf-8"))
            result.manifest_location = storage.location(manifest_path(run))
    return result


def _store(
    storage: Storage,
    run: IngestRun,
    company: Company,
    dataset: EdgarDataset,
    document: SecDocument,
    latest: dict[ManifestKey, str],
    fetched_at: datetime,
) -> ManifestRecord:
    entity_id = format_cik(company.cik)
    sha256 = hashlib.sha256(document.content).hexdigest()
    path: str | None = None
    status = FileStatus.UNCHANGED
    if latest.get((EDGAR, dataset, entity_id)) != sha256:
        relative = file_path(run, EDGAR, dataset, f"CIK{entity_id}.json")
        storage.write(relative, document.content)
        path = storage.location(relative)
        status = FileStatus.UPLOADED
    return ManifestRecord(
        ingest_run_id=run.run_id,
        source=EDGAR,
        dataset=dataset,
        entity_id=entity_id,
        source_url=document.url,
        path=path,
        sha256=sha256,
        size_bytes=len(document.content),
        last_modified=document.last_modified,
        fetched_at=fetched_at,
        status=status,
    )
