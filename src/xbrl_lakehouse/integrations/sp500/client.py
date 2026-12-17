import csv
import io

import httpx
from pydantic import ValidationError

from xbrl_lakehouse.integrations.sp500.errors import Sp500Error
from xbrl_lakehouse.integrations.sp500.schemas import IndexMember
from xbrl_lakehouse.integrations.sp500.settings import Sp500Settings


class Sp500Client:
    """The members of the S&P 500 with their CIKs: Wikipedia's list, as the
    datasets/s-and-p-500-companies repository publishes it."""

    # About 503 rows. Far fewer means a cut-off or restructured list.
    MIN_MEMBERS = 450

    def __init__(
        self, *, settings: Sp500Settings, transport: httpx.BaseTransport | None = None
    ) -> None:
        self._url = str(settings.url)
        self._timeout = settings.timeout_seconds
        self._transport = transport

    def members(self) -> list[IndexMember]:
        """One per company, in the list's order: the first share class of those
        with two."""
        try:
            with httpx.Client(
                timeout=self._timeout, transport=self._transport
            ) as client:
                response = client.get(self._url).raise_for_status()
            rows = csv.DictReader(io.StringIO(response.text))
            members = [IndexMember.model_validate(row) for row in rows]
        except (httpx.HTTPError, ValidationError) as exc:
            raise Sp500Error(f"{self._url}: {exc}") from exc
        if len(members) < self.MIN_MEMBERS:
            raise Sp500Error(f"{self._url}: only {len(members)} members")
        first: dict[int, IndexMember] = {}
        for member in members:
            first.setdefault(member.cik, member)
        return list(first.values())
