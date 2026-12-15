import pytest

from xbrl_lakehouse.integrations.databricks.schemas import VolumePath


@pytest.mark.parametrize(
    "path",
    [
        "/Volumes/xbrl_lakehouse/landing/raw_files",
        "/Volumes/xbrl_lakehouse/landing/raw_files/",
    ],
)
def test_parse_volume_root(path: str) -> None:
    volume = VolumePath.parse(path=path)

    assert (volume.catalog, volume.schema_name, volume.volume) == (
        "xbrl_lakehouse",
        "landing",
        "raw_files",
    )
    assert volume.path == "/Volumes/xbrl_lakehouse/landing/raw_files"


@pytest.mark.parametrize(
    "path",
    [
        "/Volumes/xbrl_lakehouse/landing",
        "/Volumes/xbrl_lakehouse/landing/raw_files/edgar",
        "/tmp/landing/raw_files",
        "Volumes/a/b/c",
    ],
)
def test_parse_refuses_anything_but_a_volume_root(path: str) -> None:
    with pytest.raises(ValueError, match="not a volume root"):
        VolumePath.parse(path=path)
