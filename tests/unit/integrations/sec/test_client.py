from collections.abc import Callable

import httpx
import pytest
from pydantic import ValidationError

from xbrl_lakehouse.integrations.sec.client import SecClient
from xbrl_lakehouse.integrations.sec.errors import (
    SecAccessDeniedError,
    SecNotFoundError,
    SecRequestError,
)
from xbrl_lakehouse.integrations.sec.settings import SecSettings

USER_AGENT = "xbrl-lakehouse-tests tests@example.com"


def make_settings(**overrides: object) -> SecSettings:
    values: dict[str, object] = {"user_agent": USER_AGENT, "max_retries": 0}
    values.update(overrides)
    return SecSettings.model_validate(values)


def make_client(
    *,
    handler: Callable[[httpx.Request], httpx.Response],
) -> tuple[SecClient, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def recording(request: httpx.Request, /) -> httpx.Response:
        seen.append(request)
        return handler(request)

    return SecClient(
        settings=make_settings(), transport=httpx.MockTransport(recording)
    ), seen


def test_company_facts_url_user_agent_and_raw_bytes() -> None:
    body = b'{"cik": 320193, "facts": {}}'
    client, seen = make_client(
        handler=lambda request: httpx.Response(
            200,
            content=body,
            headers={"Last-Modified": "Sat, 12 Dec 2026 10:00:00 GMT"},
        )
    )

    document = client.get_company_facts(cik=320193)

    assert (
        seen[0].url == "https://data.sec.gov/api/xbrl/companyfacts/CIK0000320193.json"
    )
    assert seen[0].headers["User-Agent"] == USER_AGENT
    assert document.content == body
    assert document.url == str(seen[0].url)
    assert document.last_modified == "Sat, 12 Dec 2026 10:00:00 GMT"


def test_submissions_url() -> None:
    client, seen = make_client(
        handler=lambda request: httpx.Response(200, content=b"{}")
    )

    client.get_submissions(cik=104169)

    assert seen[0].url == "https://data.sec.gov/submissions/CIK0000104169.json"


def test_submissions_history_file_url() -> None:
    client, seen = make_client(
        handler=lambda request: httpx.Response(200, content=b"{}")
    )

    client.get_submissions_history_file(name="CIK0000104169-submissions-001.json")

    assert (
        seen[0].url
        == "https://data.sec.gov/submissions/CIK0000104169-submissions-001.json"
    )


@pytest.mark.parametrize(
    "name", ["../companyfacts/CIK0000320193.json", "CIK104169-submissions-001.json"]
)
def test_submissions_history_file_rejects_other_names(name: str) -> None:
    client, seen = make_client(handler=lambda request: httpx.Response(200))

    with pytest.raises(ValueError):
        client.get_submissions_history_file(name=name)
    assert seen == []


@pytest.mark.parametrize(
    ("status", "error"),
    [(403, SecAccessDeniedError), (404, SecNotFoundError), (500, SecRequestError)],
)
def test_maps_statuses_to_errors(status: int, error: type[Exception]) -> None:
    client, _ = make_client(handler=lambda request: httpx.Response(status))

    with pytest.raises(error):
        client.get_company_facts(cik=320193)


def test_network_failure_becomes_a_request_error() -> None:
    def handler(request: httpx.Request, /) -> httpx.Response:
        raise httpx.ReadTimeout("slow", request=request)

    client, _ = make_client(handler=handler)

    with pytest.raises(SecRequestError, match="slow"):
        client.get_submissions(cik=320193)


@pytest.mark.parametrize(
    "error", [httpx.DecodingError("bad gzip"), httpx.TooManyRedirects("loop")]
)
def test_an_unreadable_response_becomes_a_request_error(
    error: httpx.RequestError,
) -> None:
    def handler(request: httpx.Request, /) -> httpx.Response:
        raise error

    client, _ = make_client(handler=handler)

    with pytest.raises(SecRequestError):
        client.get_company_facts(cik=320193)


def test_a_corrupt_gzip_body_becomes_a_request_error() -> None:
    client, _ = make_client(
        handler=lambda request: httpx.Response(
            200, headers={"Content-Encoding": "gzip"}, content=b"not gzip"
        )
    )

    with pytest.raises(SecRequestError, match="DecodingError"):
        client.get_company_facts(cik=320193)


@pytest.mark.parametrize("user_agent", ["", "xbrl-lakehouse", "jane@example.com"])
def test_settings_require_a_name_and_an_email(user_agent: str) -> None:
    with pytest.raises(ValidationError, match="SEC_USER_AGENT"):
        make_settings(user_agent=user_agent)


@pytest.mark.parametrize("base_url", ["data.sec.gov", "ftp://data.sec.gov", ""])
def test_settings_require_an_http_base_url(base_url: str) -> None:
    with pytest.raises(ValidationError, match="base_url"):
        make_settings(base_url=base_url)


def test_a_trailing_slash_in_the_base_url_is_ignored() -> None:
    settings = make_settings(base_url="https://sec.test/")
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request, /) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, content=b"{}")

    SecClient(
        settings=settings, transport=httpx.MockTransport(handler)
    ).get_submissions(cik=1)

    assert str(seen[0].url) == "https://sec.test/submissions/CIK0000000001.json"


def test_settings_cap_the_request_rate_at_the_sec_limit() -> None:
    with pytest.raises(ValidationError):
        make_settings(max_requests_per_second=11)
