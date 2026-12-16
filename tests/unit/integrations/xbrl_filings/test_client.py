from collections.abc import Callable

import httpx
import pytest
from pydantic import ValidationError

from xbrl_lakehouse.integrations.xbrl_filings.client import XbrlFilingsClient
from xbrl_lakehouse.integrations.xbrl_filings.errors import (
    XbrlFilingsNotFoundError,
    XbrlFilingsRequestError,
)
from xbrl_lakehouse.integrations.xbrl_filings.settings import XbrlFilingsSettings

USER_AGENT = "xbrl-lakehouse-tests tests@example.com"
LAST_MODIFIED = "Mon, 14 Dec 2026 06:00:00 GMT"
JSON_PATH = "/2138001CNF45JP5XZK38/2025-12-31/ESEF/FI/0/kone-2025-12-31-en.json"


def make_settings(**overrides: object) -> XbrlFilingsSettings:
    values: dict[str, object] = {
        "XBRL_FILINGS_USER_AGENT": USER_AGENT,
        "max_retries": 0,
    }
    values.update(overrides)
    return XbrlFilingsSettings.model_validate(values)


def make_client(
    *,
    handler: Callable[[httpx.Request], httpx.Response],
) -> tuple[XbrlFilingsClient, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def recording(request: httpx.Request, /) -> httpx.Response:
        """httpx calls the transport handler with the request, by position."""
        seen.append(request)
        return handler(request)

    client = XbrlFilingsClient(
        settings=make_settings(), transport=httpx.MockTransport(recording)
    )
    return client, seen


def test_index_url_user_agent_and_raw_bytes() -> None:
    client, seen = make_client(
        handler=lambda request: httpx.Response(
            200, content=b'{"data": []}', headers={"Last-Modified": LAST_MODIFIED}
        )
    )

    document = client.get_index(year=2025)

    assert document is not None
    assert seen[0].url == "https://filings.xbrl.org/indexes/filings-2025.json"
    assert seen[0].headers["User-Agent"] == USER_AGENT
    assert "If-Modified-Since" not in seen[0].headers
    assert document.url == "https://filings.xbrl.org/indexes/filings-2025.json"
    assert document.content == b'{"data": []}'
    assert document.last_modified == LAST_MODIFIED


def test_a_file_is_asked_for_by_its_path_on_the_site() -> None:
    client, seen = make_client(handler=lambda request: httpx.Response(200))

    client.get_file(path=JSON_PATH)

    assert seen[0].url == f"https://filings.xbrl.org{JSON_PATH}"


@pytest.mark.parametrize(
    "path", ["2138001CNF45JP5XZK38/x.json", "/a/../../etc/passwd", "https://x/y"]
)
def test_a_path_off_the_site_is_refused(path: str) -> None:
    client, seen = make_client(handler=lambda request: httpx.Response(200))

    with pytest.raises(ValueError, match="not a path on the site"):
        client.get_file(path=path)
    assert seen == []


def test_an_unchanged_file_comes_back_as_none() -> None:
    client, seen = make_client(handler=lambda request: httpx.Response(304))

    assert client.get_file(path=JSON_PATH, if_modified_since=LAST_MODIFIED) is None
    assert seen[0].headers["If-Modified-Since"] == LAST_MODIFIED


def test_a_304_without_a_condition_is_an_error() -> None:
    client, _ = make_client(handler=lambda request: httpx.Response(304))

    with pytest.raises(XbrlFilingsRequestError, match="returned 304"):
        client.get_file(path=JSON_PATH)


def test_a_year_without_an_index_raises_not_found() -> None:
    client, _ = make_client(handler=lambda request: httpx.Response(404))

    with pytest.raises(XbrlFilingsNotFoundError) as caught:
        client.get_index(year=2027)
    assert caught.value.url == "https://filings.xbrl.org/indexes/filings-2027.json"


def test_other_statuses_and_network_errors_raise_request_errors() -> None:
    client, _ = make_client(handler=lambda request: httpx.Response(403))
    with pytest.raises(XbrlFilingsRequestError, match="returned 403"):
        client.get_index(year=2025)

    def unreachable(request: httpx.Request, /) -> httpx.Response:
        """httpx calls the transport handler with the request, by position."""
        raise httpx.ConnectError("no route", request=request)

    client, _ = make_client(handler=unreachable)
    with pytest.raises(XbrlFilingsRequestError, match="failed"):
        client.get_index(year=2025)


def test_the_sec_user_agent_serves_when_none_is_set() -> None:
    settings = XbrlFilingsSettings.model_validate({"SEC_USER_AGENT": USER_AGENT})

    assert settings.user_agent == USER_AGENT


def test_a_user_agent_without_a_contact_is_refused() -> None:
    with pytest.raises(ValidationError, match="contact email"):
        make_settings(XBRL_FILINGS_USER_AGENT="xbrl-lakehouse")
