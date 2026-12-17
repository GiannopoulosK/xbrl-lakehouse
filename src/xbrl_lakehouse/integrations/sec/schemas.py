from datetime import date

from pydantic import BaseModel, ConfigDict, Field

# EDGAR's name for a submissions history file, e.g. CIK0000104169-submissions-001.json.
SUBMISSIONS_HISTORY_FILE_PATTERN = r"^CIK\d{10}-submissions-\d{3}\.json$"
# A Financial Statement Data Sets quarter, as the SEC names its ZIP, e.g. 2025q1.
FSDS_QUARTER_PATTERN = r"^\d{4}q[1-4]$"


class SecDocument(BaseModel):
    model_config = ConfigDict(frozen=True)

    url: str
    content: bytes
    last_modified: str | None


class SubmissionsHistoryFile(BaseModel):
    """One older-filings file listed in a submissions document. Only the name is
    read: EDGAR's filingCount, filingFrom and filingTo are ignored, so a change to
    them cannot stop the history files from being listed."""

    name: str = Field(pattern=SUBMISSIONS_HISTORY_FILE_PATTERN)


class SubmissionsFilings(BaseModel):
    files: list[SubmissionsHistoryFile] = Field(default_factory=list)


class Submissions(BaseModel):
    """The parts of a submissions document the downloader reads. Other fields are ignored."""

    cik: str
    filings: SubmissionsFilings


class ConceptFact(BaseModel):
    """One value of a concept, as one filing states it."""

    end: date
    accn: str
    # The fiscal year the filing says it is for. Not always right (ADR 17).
    fy: int | None
    form: str
    filed: date


class CompanyConcept(BaseModel):
    """Every value a company has reported for one concept, by unit."""

    units: dict[str, list[ConceptFact]]
