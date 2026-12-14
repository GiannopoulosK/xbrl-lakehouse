import secrets
from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class EdgarDataset(StrEnum):
    SUBMISSIONS = "submissions"
    # Older filings that do not fit in the submissions document.
    SUBMISSIONS_HISTORY = "submissions_history"
    COMPANYFACTS = "companyfacts"


class FileStatus(StrEnum):
    UPLOADED = "uploaded"
    # Same SHA-256 as the last upload of this file, so it was not uploaded again.
    UNCHANGED = "unchanged"


class ManifestRecord(BaseModel):
    """One file the downloader fetched. Bronze loads these into ops.ingest_manifest."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    ingest_run_id: str
    source: str
    dataset: str
    entity_id: str
    source_url: str
    # Full location in the landing volume. None when the file was unchanged.
    path: str | None
    sha256: str
    size_bytes: int
    last_modified: str | None
    fetched_at: datetime
    status: FileStatus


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
