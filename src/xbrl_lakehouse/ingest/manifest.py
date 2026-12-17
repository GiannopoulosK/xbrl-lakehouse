from collections.abc import Iterable

from xbrl_lakehouse.common.landing import LandingLayout
from xbrl_lakehouse.ingest.protocols import Storage
from xbrl_lakehouse.ingest.schemas import FileStatus, IngestRun, ManifestRecord


class ManifestStore:
    """The run manifests in storage: one JSONL file of ManifestRecords per run, at
    manifests/{ingest_date}/{ingest_run_id}.jsonl (ADR 3)."""

    DIRECTORY = LandingLayout.MANIFEST_DIR

    def __init__(self, *, storage: Storage) -> None:
        self._storage = storage

    @staticmethod
    def path(*, run: IngestRun) -> str:
        return LandingLayout.manifest_path(
            ingest_date=run.ingest_date, run_id=run.run_id
        )

    @staticmethod
    def parse(*, content: bytes) -> list[ManifestRecord]:
        """The records of one manifest file. Blank lines are skipped."""
        return [
            ManifestRecord.model_validate_json(line)
            for line in content.decode("utf-8").splitlines()
            if line.strip()
        ]

    def write(self, *, run: IngestRun, records: Iterable[ManifestRecord]) -> str:
        """Write the run's manifest and return its full location."""
        path = self.path(run=run)
        body = "".join(r.model_dump_json() + "\n" for r in records)
        self._storage.write(path=path, data=body.encode("utf-8"))
        return self._storage.location(path=path)

    def read(self, *, path: str) -> list[ManifestRecord]:
        return self.parse(content=self._storage.read(path=path))

    def read_all(self) -> list[ManifestRecord]:
        """The records of every manifest, in path order (not necessarily time order)."""
        return [
            record
            for path in self._storage.list_files(prefix=self.DIRECTORY)
            if path.endswith(".jsonl")
            for record in self.read(path=path)
        ]

    def latest_uploads(self) -> dict[str, ManifestRecord]:
        """The most recent uploaded record of each source URL, across all manifests."""
        return self.latest_records(statuses={FileStatus.UPLOADED})

    def latest_records(self, *, statuses: set[FileStatus]) -> dict[str, ManifestRecord]:
        """The most recent record of each source URL with one of the statuses,
        across all manifests."""
        return self.latest_of(records=self.read_all(), statuses=statuses)

    @staticmethod
    def latest_of(
        *, records: Iterable[ManifestRecord], statuses: set[FileStatus]
    ) -> dict[str, ManifestRecord]:
        latest: dict[str, ManifestRecord] = {}
        for record in records:
            if record.status not in statuses or record.source_url is None:
                continue
            seen = latest.get(record.source_url)
            if seen is None or record.fetched_at > seen.fetched_at:
                latest[record.source_url] = record
        return latest

    def landed_files(
        self, *, records: Iterable[ManifestRecord]
    ) -> list[ManifestRecord]:
        """The uploaded record that holds each record's file: the record itself, or
        for an unchanged file, the latest upload of the same URL with the same hash.
        A skipped file was never kept, so it has none and is left out.

        Raises ValueError for a failed download, which has no file, and for an
        unchanged file with no such upload.
        """
        uploads: dict[tuple[str | None, str | None], ManifestRecord] = {}
        for upload in self.read_all():
            if upload.status is not FileStatus.UPLOADED:
                continue
            key = (upload.source_url, upload.sha256)
            seen = uploads.get(key)
            if seen is None or upload.fetched_at > seen.fetched_at:
                uploads[key] = upload

        landed: list[ManifestRecord] = []
        for record in records:
            if record.status is FileStatus.UPLOADED:
                landed.append(record)
                continue
            if record.status is FileStatus.SKIPPED:
                continue
            if record.status is FileStatus.FAILED:
                raise ValueError(
                    f"{record.dataset} of {record.entity_id} failed in run "
                    f"{record.ingest_run_id}: {record.error}"
                )
            earlier = uploads.get((record.source_url, record.sha256))
            if earlier is None:
                raise ValueError(
                    f"{record.source_url} ({record.sha256}) was never uploaded"
                )
            landed.append(earlier)
        return landed
