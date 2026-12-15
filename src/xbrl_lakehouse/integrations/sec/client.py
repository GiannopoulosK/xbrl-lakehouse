import re
from types import TracebackType
from typing import Self

import httpx

from xbrl_lakehouse.integrations.sec.errors import (
    SecAccessDeniedError,
    SecNotFoundError,
    SecRequestError,
)
from xbrl_lakehouse.integrations.sec.http_adapter import (
    HttpAdapter,
    RateLimiter,
    RetryPolicy,
)
from xbrl_lakehouse.integrations.sec.schemas import (
    SUBMISSIONS_HISTORY_FILE_PATTERN,
    SecDocument,
)
from xbrl_lakehouse.integrations.sec.service import SecService
from xbrl_lakehouse.integrations.sec.settings import SecSettings


class SecClient:
    """The data.sec.gov endpoints the pipeline uses.

    Responses come back as raw bytes: Bronze stores exactly what the SEC returned,
    and parsing happens later, in Silver.
    """

    def __init__(
        self,
        *,
        settings: SecSettings,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self._base_url = str(settings.base_url).rstrip("/")
        self._adapter = HttpAdapter(
            client=httpx.Client(
                headers={"User-Agent": settings.user_agent},
                timeout=settings.timeout_seconds,
                follow_redirects=True,
                transport=transport,
            ),
            limiter=RateLimiter(max_per_second=settings.max_requests_per_second),
            retry=RetryPolicy(max_retries=settings.max_retries),
        )

    def get_submissions(self, *, cik: int) -> SecDocument:
        """The company's filing list: accession numbers, forms, dates, documents."""
        return self._get(
            url=f"{self._base_url}/submissions/CIK{SecService.format_cik(cik=cik)}.json"
        )

    def get_submissions_history_file(self, *, name: str) -> SecDocument:
        """One of the files holding older filings, as named in a submissions document."""
        if not re.fullmatch(SUBMISSIONS_HISTORY_FILE_PATTERN, name):
            raise ValueError(f"not a submissions file name: {name}")
        return self._get(url=f"{self._base_url}/submissions/{name}")

    def get_company_facts(self, *, cik: int) -> SecDocument:
        """Every standard-taxonomy XBRL fact the company has reported."""
        return self._get(
            url=f"{self._base_url}/api/xbrl/companyfacts/CIK{SecService.format_cik(cik=cik)}.json"
        )

    def _get(self, *, url: str) -> SecDocument:
        try:
            response = self._adapter.get(url=url)
        except httpx.RequestError as exc:
            # Transport errors, and also a body that does not decode or too many
            # redirects: anything that leaves no usable response.
            raise SecRequestError(
                message=f"GET {url} failed: {exc!r}", url=url
            ) from exc

        status = response.status_code
        if status == 200:
            return SecDocument(
                url=url,
                content=response.content,
                last_modified=response.headers.get("Last-Modified"),
            )
        if status == 403:
            raise SecAccessDeniedError(
                message=f"GET {url} returned 403. Check SEC_USER_AGENT and the request rate.",
                url=url,
            )
        if status == 404:
            raise SecNotFoundError(message=f"GET {url} returned 404", url=url)
        raise SecRequestError(message=f"GET {url} returned {status}", url=url)

    def close(self) -> None:
        self._adapter.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        self.close()
