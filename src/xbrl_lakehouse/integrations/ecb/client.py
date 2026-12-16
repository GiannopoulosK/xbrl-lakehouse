from types import TracebackType
from typing import Self

import httpx

from xbrl_lakehouse.integrations.ecb.errors import EcbNoDataError, EcbRequestError
from xbrl_lakehouse.integrations.ecb.schemas import EcbDocument
from xbrl_lakehouse.integrations.ecb.settings import EcbSettings
from xbrl_lakehouse.integrations.http_adapter import (
    HttpAdapter,
    RateLimiter,
    RetryPolicy,
)


class EcbClient:
    """The euro foreign exchange reference rates of the ECB Data Portal (ADR 15).

    One request per calendar year: every currency's daily rate against the euro
    (series D.*.EUR.SP00.A), as CSV with only the data columns. The CSV comes
    back as raw bytes; Silver parses it. A request may be conditional: with
    if_modified_since (a Last-Modified value of an earlier download), an
    unchanged file comes back as None. The portal's Last-Modified is the time
    the whole dataset was last updated, so it changes every working day for
    every year.
    """

    # Daily (D) rates of every currency against the euro, the reference
    # (spot, SP00) rate, as an average (A): the ECB's published reference rate.
    SERIES = "D..EUR.SP00.A"

    def __init__(
        self,
        *,
        settings: EcbSettings,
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

    def year_url(self, *, year: int) -> str:
        return (
            f"{self._base_url}/{self.SERIES}?startPeriod={year}-01-01"
            f"&endPeriod={year}-12-31&format=csvdata&detail=dataonly"
        )

    def get_year(
        self, *, year: int, if_modified_since: str | None = None
    ) -> EcbDocument | None:
        """Every currency's daily reference rates of one calendar year. Raises
        EcbNoDataError for a year with no rates yet."""
        url = self.year_url(year=year)
        headers = (
            {"If-Modified-Since": if_modified_since} if if_modified_since else None
        )
        try:
            response = self._adapter.get(url=url, headers=headers)
        except httpx.RequestError as exc:
            raise EcbRequestError(
                message=f"GET {url} failed: {exc!r}", url=url
            ) from exc
        status = response.status_code
        if status == 304 and if_modified_since:
            return None
        if status == 404 or (status == 200 and not response.content.strip()):
            raise EcbNoDataError(message=f"GET {url}: no rates", url=url)
        if status == 200:
            return EcbDocument(
                url=url,
                content=response.content,
                last_modified=response.headers.get("Last-Modified"),
            )
        raise EcbRequestError(message=f"GET {url} returned {status}", url=url)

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
