from types import TracebackType
from typing import Self

import httpx

from xbrl_lakehouse.integrations.http_adapter import (
    HttpAdapter,
    RateLimiter,
    RetryPolicy,
)
from xbrl_lakehouse.integrations.xbrl_filings.errors import (
    XbrlFilingsNotFoundError,
    XbrlFilingsRequestError,
)
from xbrl_lakehouse.integrations.xbrl_filings.schemas import XbrlFilingsDocument
from xbrl_lakehouse.integrations.xbrl_filings.settings import XbrlFilingsSettings


class XbrlFilingsClient:
    """The filings.xbrl.org files the pipeline uses: the yearly index files and
    each filing's xBRL-JSON report.

    Responses come back as raw bytes; parsing happens in the downloader's
    selection (XbrlFilingsService) and in Silver. Every request may be
    conditional: with if_modified_since (a Last-Modified value of an earlier
    download), an unchanged file comes back as None.
    """

    def __init__(
        self,
        *,
        settings: XbrlFilingsSettings,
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

    def index_url(self, *, year: int) -> str:
        return f"{self._base_url}/indexes/filings-{year}.json"

    def file_url(self, *, path: str) -> str:
        """The URL of a file of a filing, by its path on the site (an index's
        json_url)."""
        if not path.startswith("/") or ".." in path:
            raise ValueError(f"not a path on the site: {path}")
        return f"{self._base_url}{path}"

    def get_index(
        self, *, year: int, if_modified_since: str | None = None
    ) -> XbrlFilingsDocument | None:
        """Every filing with a period end in that calendar year, with its entity.
        Raises XbrlFilingsNotFoundError for a year with no filings."""
        return self._get(
            url=self.index_url(year=year), if_modified_since=if_modified_since
        )

    def get_file(
        self, *, path: str, if_modified_since: str | None = None
    ) -> XbrlFilingsDocument | None:
        """A file of a filing, by its path on the site (an index's json_url)."""
        return self._get(
            url=self.file_url(path=path), if_modified_since=if_modified_since
        )

    def _get(
        self, *, url: str, if_modified_since: str | None
    ) -> XbrlFilingsDocument | None:
        headers = (
            {"If-Modified-Since": if_modified_since} if if_modified_since else None
        )
        try:
            response = self._adapter.get(url=url, headers=headers)
        except httpx.RequestError as exc:
            raise XbrlFilingsRequestError(
                message=f"GET {url} failed: {exc!r}", url=url
            ) from exc
        status = response.status_code
        if status == 304 and if_modified_since:
            return None
        if status == 200:
            return XbrlFilingsDocument(
                url=url,
                content=response.content,
                last_modified=response.headers.get("Last-Modified"),
            )
        if status == 404:
            raise XbrlFilingsNotFoundError(message=f"GET {url} returned 404", url=url)
        raise XbrlFilingsRequestError(message=f"GET {url} returned {status}", url=url)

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
