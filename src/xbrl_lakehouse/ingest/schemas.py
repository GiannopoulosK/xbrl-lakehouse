import secrets
from datetime import UTC, datetime
from enum import StrEnum
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


class EdgarDataset(StrEnum):
    SUBMISSIONS = "submissions"
    # Older filings that do not fit in the submissions document.
    SUBMISSIONS_HISTORY = "submissions_history"
    COMPANYFACTS = "companyfacts"


class FileStatus(StrEnum):
    UPLOADED = "uploaded"
    # Same SHA-256 as the last upload of this file, so it was not uploaded again.
    UNCHANGED = "unchanged"
    # The download failed. Recorded so the manifest lists every file a run tried.
    FAILED = "failed"


class ManifestRecord(BaseModel):
    """One file the downloader tried to fetch. Bronze loads these into
    ops.ingest_manifest."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    ingest_run_id: str
    source: str
    dataset: str
    entity_id: str
    # None only for a failure that happened before a URL was known.
    source_url: str | None
    # Full location in the landing volume. Only uploaded files have one.
    path: str | None
    # None for a failed download, which has no content.
    sha256: str | None
    size_bytes: int | None
    last_modified: str | None
    fetched_at: datetime
    status: FileStatus
    # Why the download failed. Absent from manifests written before failures were
    # recorded.
    error: str | None = None

    @model_validator(mode="after")
    def _fields_match_status(self) -> Self:
        failed = self.status is FileStatus.FAILED
        if failed != (self.error is not None):
            raise ValueError("error is set exactly when the status is failed")
        if not failed and (
            self.source_url is None or self.sha256 is None or self.size_bytes is None
        ):
            raise ValueError(f"a {self.status} file needs source_url, sha256, size")
        if (self.status is FileStatus.UPLOADED) != (self.path is not None):
            raise ValueError("path is set exactly when the status is uploaded")
        return self


class IngestRun(BaseModel):
    model_config = ConfigDict(frozen=True)

    run_id: str
    started_at: datetime

    @classmethod
    def start(cls, now: datetime | None = None) -> "IngestRun":
        started_at = now or datetime.now(UTC)
        run_id = f"{started_at:%Y%m%dT%H%M%SZ}-{secrets.token_hex(4)}"
        return cls(run_id=run_id, started_at=started_at)

    @property
    def ingest_date(self) -> str:
        return self.started_at.date().isoformat()


class IngestResult(BaseModel):
    run: IngestRun
    records: list[ManifestRecord] = Field(default_factory=list)
    failures: list[str] = Field(default_factory=list)
    manifest_location: str | None = None

    def count(self, status: FileStatus) -> int:
        return sum(1 for r in self.records if r.status is status)
