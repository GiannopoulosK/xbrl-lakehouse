from pydantic import ValidationError

from xbrl_lakehouse.integrations.sec.errors import SecResponseError
from xbrl_lakehouse.integrations.sec.schemas import (
    CompanyConcept,
    SecDocument,
    Submissions,
)


class SecService:
    """Knowledge about EDGAR's documents that goes beyond fetching them."""

    @staticmethod
    def format_cik(*, cik: int) -> str:
        """The 10-digit, zero-padded form EDGAR uses in URLs and file names."""
        if cik <= 0 or cik >= 10**10:
            raise ValueError(f"not a valid CIK: {cik}")
        return f"{cik:010d}"

    @staticmethod
    def submissions_history_files(*, document: SecDocument) -> list[str]:
        """Names of the files that hold a company's older filings.

        A submissions document lists only the most recent filings (about 1,000).
        EDGAR puts the rest in extra files named under filings.files.
        """
        try:
            submissions = Submissions.model_validate_json(document.content)
        except ValidationError as exc:
            raise SecResponseError(
                message=f"{document.url} is not a submissions document: {exc}",
                url=document.url,
            ) from exc
        return [f.name for f in submissions.filings.files]

    @staticmethod
    def company_concept(*, document: SecDocument) -> CompanyConcept:
        try:
            return CompanyConcept.model_validate_json(document.content)
        except ValidationError as exc:
            raise SecResponseError(
                message=f"{document.url} is not a company concept: {exc}",
                url=document.url,
            ) from exc
