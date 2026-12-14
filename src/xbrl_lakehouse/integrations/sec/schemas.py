from datetime import date

from pydantic import BaseModel, ConfigDict, Field

# EDGAR's name for a submissions history file, e.g. CIK0000104169-submissions-001.json.
SUBMISSIONS_FILE_PATTERN = r"^CIK\d{10}-submissions-\d{3}\.json$"


class SecDocument(BaseModel):
    model_config = ConfigDict(frozen=True)

    url: str
    content: bytes
    last_modified: str | None


class SubmissionsFile(BaseModel):
    """One older-filings file listed in a submissions document."""

    name: str = Field(pattern=SUBMISSIONS_FILE_PATTERN)
    filing_count: int = Field(alias="filingCount")
    filing_from: date = Field(alias="filingFrom")
    filing_to: date = Field(alias="filingTo")


class SubmissionsFilings(BaseModel):
    files: list[SubmissionsFile] = Field(default_factory=list)


class Submissions(BaseModel):
    """The parts of a submissions document the downloader reads. Other fields are ignored."""

    cik: str
    filings: SubmissionsFilings
