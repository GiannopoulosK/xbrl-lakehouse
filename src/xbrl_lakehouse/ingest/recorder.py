import hashlib
import logging
from collections.abc import Callable
from datetime import UTC, datetime

from xbrl_lakehouse.common.landing import LandingLayout
from xbrl_lakehouse.ingest.manifest import ManifestStore
from xbrl_lakehouse.ingest.protocols import Storage
from xbrl_lakehouse.ingest.schemas import (
    FileStatus,
    IngestResult,
    IngestRun,
    ManifestRecord,
)

logger = logging.getLogger(__name__)


class RunRecorder:
    """The record keeping of one downloader run of one source: which files it
    stored, found unchanged, skipped or failed, and the run's manifest (ADR 3).

    `start` reads the earlier manifests. A downloaded file is written to storage
    only if its SHA-256 differs from the last upload of its URL. Every file the
    run tried gets a manifest record, and `finish` writes the manifest.
    """

    def __init__(
        self,
        *,
        source: str,
        storage: Storage,
        run: IngestRun,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self._source = source
        self._storage = storage
        self._run = run
        self._clock = clock
        self._manifests = ManifestStore(storage=storage)
        self._uploads: dict[str, ManifestRecord] = {}
        self._result = IngestResult(run=run)

    @property
    def result(self) -> IngestResult:
        """The run so far: complete after finish, partial if the run stopped."""
        return self._result

    def start(self, *, statuses: set[FileStatus]) -> dict[str, ManifestRecord]:
        """Read the earlier manifests. Returns the latest record of each URL with
        one of the statuses."""
        self._uploads = self._manifests.latest_uploads()
        return self._manifests.latest_records(statuses=statuses)

    def read_upload(self, *, url: str) -> bytes:
        """The landed bytes of the latest upload of url."""
        upload = self._uploads.get(url)
        if upload is None or upload.path is None:
            raise RuntimeError(f"{url} was never uploaded")
        root = self._storage.location(path="")
        return self._storage.read(path=upload.path.removeprefix(root).lstrip("/"))

    def again(self, *, record: ManifestRecord, status: FileStatus) -> ManifestRecord:
        """An earlier record of a file this run found not modified."""
        return record.model_copy(
            update={
                "ingest_run_id": self._run.run_id,
                "path": None,
                "fetched_at": self._clock(),
                "status": status,
            }
        )

    def store(
        self,
        *,
        entity_id: str,
        dataset: str,
        filename: str,
        url: str,
        content: bytes,
        last_modified: str | None,
        keep: bool,
    ) -> ManifestRecord:
        """Record a downloaded file; write it to storage if it is kept and differs
        from its last upload. A file not kept is recorded as skipped."""
        sha256 = hashlib.sha256(content).hexdigest()
        path: str | None = None
        status = FileStatus.SKIPPED
        if keep:
            status = FileStatus.UNCHANGED
            latest = self._uploads.get(url)
            if latest is None or latest.sha256 != sha256:
                relative = LandingLayout.file_path(
                    source=self._source,
                    ingest_date=self._run.ingest_date,
                    run_id=self._run.run_id,
                    dataset=dataset,
                    name=filename,
                )
                self._storage.write(path=relative, data=content)
                path = self._storage.location(path=relative)
                status = FileStatus.UPLOADED
        record = ManifestRecord(
            ingest_run_id=self._run.run_id,
            source=self._source,
            dataset=dataset,
            entity_id=entity_id,
            source_url=url,
            path=path,
            sha256=sha256,
            size_bytes=len(content),
            last_modified=last_modified,
            fetched_at=self._clock(),
            status=status,
        )
        if status is FileStatus.UPLOADED:
            self._uploads[url] = record
        return record

    def add(self, *, record: ManifestRecord, label: str) -> None:
        self._result.records.append(record)
        logger.info(
            "%s: %s (%s bytes)", label, record.status, record.size_bytes or "no"
        )

    def fail(
        self, *, entity_id: str, dataset: str, url: str | None, exc: Exception
    ) -> None:
        """Log the error, count it, and record it in the manifest as failed."""
        logger.error("%s %s: %s", entity_id, dataset, exc)
        self._result.failures.append(f"{entity_id} {dataset}: {exc}")
        self._result.records.append(
            ManifestRecord(
                ingest_run_id=self._run.run_id,
                source=self._source,
                dataset=dataset,
                entity_id=entity_id,
                source_url=url,
                path=None,
                sha256=None,
                size_bytes=None,
                last_modified=None,
                fetched_at=self._clock(),
                status=FileStatus.FAILED,
                error=f"{type(exc).__name__}: {exc}",
            )
        )

    def finish(self) -> IngestResult:
        """Write the run's manifest, if it recorded anything."""
        if self._result.records:
            self._result.manifest_location = self._manifests.write(
                run=self._run, records=self._result.records
            )
        return self._result

    def finish_stopped(self, *, exc: BaseException) -> None:
        """Write the manifest of a run that stopped with exc. If that fails too,
        say so on exc: its uploaded files then have no manifest record."""
        try:
            self.finish()
        except Exception as manifest_exc:
            exc.add_note(
                f"The manifest for run {self._run.run_id} could not be written "
                f"either ({manifest_exc!r}): "
                f"{self._result.count(status=FileStatus.UPLOADED)}"
                " uploaded files have no manifest record."
            )
