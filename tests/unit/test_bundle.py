from pathlib import Path
from typing import Any

import yaml

from xbrl_lakehouse.ingest.settings import IngestSettings

ROOT = Path(__file__).resolve().parents[2]


def bundle() -> dict[str, Any]:
    document: dict[str, Any] = yaml.safe_load(
        (ROOT / "databricks.yml").read_text(encoding="utf-8")
    )
    return document


def test_jobs_read_the_landing_volume_the_downloader_writes_to() -> None:
    variables = bundle()["variables"]
    landing_root = variables["landing_root"]["default"].replace(
        "${var.catalog}", variables["catalog"]["default"]
    )

    assert landing_root == IngestSettings.model_fields["landing_root"].default
