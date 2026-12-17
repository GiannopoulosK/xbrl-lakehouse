from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from xbrl_lakehouse.api.site import WebSite


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    (tmp_path / "index.html").write_text("the app")
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app-1.js").write_text("code")
    (tmp_path / "secret.txt").write_text("not to be served")
    api = FastAPI()
    api.add_api_route("/companies", lambda: ["one"])
    return TestClient(WebSite(api=api, files=tmp_path).build())


@pytest.mark.parametrize(
    "path", ["/", "/companies/0000320193", "/compare?company=1", "/secret.txt"]
)
def test_every_page_is_the_web_app(client: TestClient, path: str) -> None:
    response = client.get(path)

    assert (response.status_code, response.text) == (200, "the app")
    assert response.headers["cache-control"] == "no-cache"


def test_the_api_is_under_its_own_path(client: TestClient) -> None:
    assert client.get("/api/companies").json() == ["one"]
    assert client.get("/api/nothing").status_code == 404
    assert client.get("/api/docs").status_code == 200


def test_assets_are_files_and_a_missing_one_is_not_a_page(client: TestClient) -> None:
    assert client.get("/assets/app-1.js").text == "code"
    assert client.get("/assets/app-0.js").status_code == 404
    assert client.get("/assets/..%2fsecret.txt").status_code == 404
