from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from xbrl_lakehouse.ingest.schemas import FileStatus, ManifestRecord

BASE: dict[str, object] = {
    "ingest_run_id": "r",
    "source": "edgar",
    "dataset": "companyfacts",
    "entity_id": "0000320193",
    "source_url": "https://sec.test/a",
    "path": "/landing/a.json",
    "sha256": "abc",
    "size_bytes": 3,
    "last_modified": None,
    "fetched_at": datetime(2026, 12, 14, 9, tzinfo=UTC),
    "status": FileStatus.UPLOADED,
}
UNCHANGED = {**BASE, "path": None, "status": FileStatus.UNCHANGED}
FAILED = {
    **BASE,
    "path": None,
    "sha256": None,
    "size_bytes": None,
    "status": FileStatus.FAILED,
    "error": "SecNotFoundError: gone",
}


@pytest.mark.parametrize(
    "values", [BASE, UNCHANGED, FAILED, {**FAILED, "source_url": None}]
)
def test_valid_records(values: dict[str, object]) -> None:
    ManifestRecord.model_validate(values)


def test_a_manifest_line_without_error_is_read() -> None:
    """Manifests written before failures were recorded have no error field."""
    line = ManifestRecord.model_validate(BASE).model_dump_json(exclude={"error"})

    assert ManifestRecord.model_validate_json(line).error is None


@pytest.mark.parametrize(
    "values",
    [
        {**BASE, "path": None},
        {**UNCHANGED, "path": "/landing/a.json"},
        {**BASE, "error": "boom"},
        {**FAILED, "error": None},
        {**FAILED, "path": "/landing/a.json"},
        {**BASE, "sha256": None},
        {**UNCHANGED, "size_bytes": None},
        {**UNCHANGED, "source_url": None},
    ],
)
def test_fields_must_match_the_status(values: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        ManifestRecord.model_validate(values)
