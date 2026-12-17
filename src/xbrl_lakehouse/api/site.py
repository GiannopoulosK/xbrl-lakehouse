from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles


class WebSite:
    """The web app and the API on one address, as deployed (ADR 22): the API under
    /api, where Vite's proxy puts it in development."""

    def __init__(self, *, api: FastAPI, files: Path) -> None:
        self._api = api
        self._files = files

    def build(self) -> FastAPI:
        site = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
        site.add_middleware(GZipMiddleware)
        site.mount("/api", self._api)
        site.mount("/assets", StaticFiles(directory=self._files / "assets"))
        site.add_api_route("/{page:path}", self.page, methods=["GET", "HEAD"])
        return site

    def page(self) -> FileResponse:
        """Every other address is a page of the web app, which reads it. Not to be
        cached: it names the assets of one build."""
        return FileResponse(
            self._files / "index.html", headers={"Cache-Control": "no-cache"}
        )
