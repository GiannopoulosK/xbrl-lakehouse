import json
from collections.abc import Mapping
from datetime import date
from pathlib import Path

from xbrl_lakehouse.api.app import ApiApp
from xbrl_lakehouse.api.settings import ApiSettings


class NoWarehouse:
    """Describing the API needs no data."""

    def query(
        self, *, statement: str, parameters: Mapping[str, str | int | date]
    ) -> list[dict[str, object]]:
        raise NotImplementedError


class OpenApiFile:
    """Writes web/openapi.json, which the web app's types are generated from
    (`make web-types`). tests/unit/api/test_openapi.py checks it is current."""

    PATH = Path("web/openapi.json")

    @staticmethod
    def text() -> str:
        app = ApiApp.build(
            settings=ApiSettings(gold_schema="gold", warehouse_id="none"),
            warehouse=NoWarehouse(),
        )
        return json.dumps(app.openapi(), indent=2, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    OpenApiFile.PATH.write_text(OpenApiFile.text(), encoding="utf-8")
