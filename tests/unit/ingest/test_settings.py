import pytest
from pydantic import ValidationError

from xbrl_lakehouse.ingest.settings import IngestSettings


def test_landing_root_is_a_volume_root_without_trailing_slash(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("XBRL_LANDING_ROOT", "/Volumes/cat/landing/raw_files/")

    assert IngestSettings().landing_root == "/Volumes/cat/landing/raw_files"


@pytest.mark.parametrize(
    "root",
    [
        "/tmp/landing",
        "Volumes/cat/landing/raw_files",
        "/Volumes/cat/landing",
        "/Volumes/cat/landing/raw_files/edgar",
    ],
)
def test_other_landing_roots_are_refused(
    monkeypatch: pytest.MonkeyPatch, root: str
) -> None:
    monkeypatch.setenv("XBRL_LANDING_ROOT", root)

    with pytest.raises(ValidationError, match="not a volume root"):
        IngestSettings()
