import json
from collections import Counter
from collections.abc import Collection

from pydantic import ValidationError

from xbrl_lakehouse.integrations.xbrl_filings.errors import XbrlFilingsResponseError
from xbrl_lakehouse.integrations.xbrl_filings.schemas import (
    IndexDocument,
    IndexFiling,
    XbrlFilingsDocument,
)


class XbrlFilingsService:
    """Reading what filings.xbrl.org returns: index files and xBRL-JSON reports."""

    @staticmethod
    def index_filings(
        *, document: XbrlFilingsDocument, leis: Collection[str]
    ) -> list[IndexFiling]:
        """The filings of an index file by the entities with these LEIs. Other
        entries are not checked: the index holds malformed ones."""
        try:
            return IndexDocument.model_validate_json(document.content).filings(
                leis=leis
            )
        except ValidationError as exc:
            raise XbrlFilingsResponseError(
                message=f"{document.url} is not an index file, or has a malformed "
                f"filing of the entities asked for: {exc}",
                url=document.url,
            ) from exc

    @staticmethod
    def report_language(*, document: XbrlFilingsDocument) -> str | None:
        """The language most of an xBRL-JSON report's text facts are in, e.g. en
        or fi; None when it has no text facts. A country can publish a report in
        more than one language, and the file name does not always say which."""
        try:
            facts = json.loads(document.content)["facts"].values()
            languages = Counter(
                str(f["dimensions"]["language"]).lower()
                for f in facts
                if "language" in f.get("dimensions", {})
            )
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise XbrlFilingsResponseError(
                message=f"{document.url} is not an xBRL-JSON report: {exc!r}",
                url=document.url,
            ) from exc
        if not languages:
            return None
        return languages.most_common(1)[0][0]

    @staticmethod
    def is_english(*, language: str | None) -> bool:
        return language is not None and language.split("-")[0] == "en"
