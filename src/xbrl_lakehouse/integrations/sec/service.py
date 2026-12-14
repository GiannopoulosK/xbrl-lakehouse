from pydantic import ValidationError

from xbrl_lakehouse.integrations.sec.errors import SecResponseError
from xbrl_lakehouse.integrations.sec.schemas import SecDocument, Submissions


class SecService:
    """Knowledge about EDGAR's documents that goes beyond fetching them."""

    @staticmethod
    def submissions_history_files(document: SecDocument) -> list[str]:
        """Names of the files that hold a company's older filings.

        A submissions document lists only the most recent filings (about 1,000).
        EDGAR puts the rest in extra files named under filings.files.
        """
        try:
            submissions = Submissions.model_validate_json(document.content)
        except ValidationError as exc:
            raise SecResponseError(
                f"{document.url} is not a submissions document: {exc}"
            ) from exc
        return [f.name for f in submissions.filings.files]
