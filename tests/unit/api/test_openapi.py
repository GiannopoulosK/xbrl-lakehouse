from pathlib import Path

from xbrl_lakehouse.api.openapi import OpenApiFile

ROOT = Path(__file__).resolve().parents[3]


def test_the_web_app_types_describe_this_api() -> None:
    committed = (ROOT / OpenApiFile.PATH).read_text(encoding="utf-8")

    assert committed == OpenApiFile.text(), "run make web-types"
