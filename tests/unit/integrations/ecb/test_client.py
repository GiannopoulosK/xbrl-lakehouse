from collections.abc import Callable

import httpx
import pytest

from xbrl_lakehouse.integrations.ecb.client import EcbClient
from xbrl_lakehouse.integrations.ecb.errors import EcbNoDataError, EcbRequestError
from xbrl_lakehouse.integrations.ecb.settings import EcbSettings

LAST_MODIFIED = "Tue, 15 Dec 2026 14:57:03 GMT"
CSV = b"KEY,FREQ,CURRENCY,CURRENCY_DENOM,EXR_TYPE,EXR_SUFFIX,TIME_PERIOD,OBS_VALUE\n"


def make_client(
    *, handler: Callable[[httpx.Request], httpx.Response]
) -> tuple[EcbClient, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def recording(request: httpx.Request, /) -> httpx.Response:
        """httpx calls the transport handler with the request, by position."""
        seen.append(request)
        return handler(request)

    client = EcbClient(
        settings=EcbSettings(max_retries=0), transport=httpx.MockTransport(recording)
    )
    return client, seen


def test_a_year_of_every_currency_as_raw_csv() -> None:
    client, seen = make_client(
        handler=lambda request: httpx.Response(
            200, content=CSV, headers={"Last-Modified": LAST_MODIFIED}
        )
    )

    document = client.get_year(year=2025)

    assert document is not None
    url = seen[0].url
    assert url.path == "/service/data/EXR/D..EUR.SP00.A"
    assert dict(url.params) == {
        "startPeriod": "2025-01-01",
        "endPeriod": "2025-12-31",
        "format": "csvdata",
        "detail": "dataonly",
    }
    assert seen[0].headers["User-Agent"] == "xbrl-lakehouse"
    assert "If-Modified-Since" not in seen[0].headers
    assert document.url == str(url) == client.year_url(year=2025)
    assert document.content == CSV
    assert document.last_modified == LAST_MODIFIED


def test_not_modified_is_none() -> None:
    client, seen = make_client(handler=lambda request: httpx.Response(304))

    assert client.get_year(year=2025, if_modified_since=LAST_MODIFIED) is None
    assert seen[0].headers["If-Modified-Since"] == LAST_MODIFIED


@pytest.mark.parametrize(
    ("status", "content"), [(200, b""), (200, b"\n"), (404, b"No results")]
)
def test_a_year_without_rates(status: int, content: bytes) -> None:
    client, _ = make_client(
        handler=lambda request: httpx.Response(status, content=content)
    )

    with pytest.raises(EcbNoDataError):
        client.get_year(year=2030)


def test_other_failures_are_request_errors() -> None:
    client, _ = make_client(handler=lambda request: httpx.Response(403))

    with pytest.raises(EcbRequestError, match="returned 403") as error:
        client.get_year(year=2025)
    assert error.value.url == client.year_url(year=2025)


def test_a_network_error_is_a_request_error() -> None:
    def refuse(request: httpx.Request, /) -> httpx.Response:
        """httpx calls the transport handler with the request, by position."""
        raise httpx.ConnectError("refused", request=request)

    client, _ = make_client(handler=refuse)

    with pytest.raises(EcbRequestError, match="failed"):
        client.get_year(year=2025)
