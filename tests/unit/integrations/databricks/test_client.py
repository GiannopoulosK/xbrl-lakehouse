from unittest.mock import MagicMock

from databricks.sdk.errors import NotFound
from databricks.sdk.service.catalog import VolumeType

from xbrl_lakehouse.integrations.databricks.client import DatabricksClient
from xbrl_lakehouse.integrations.databricks.schemas import VolumePath

LANDING = VolumePath(catalog="cat", schema_name="landing", volume="raw_files")


def missing(workspace: MagicMock) -> MagicMock:
    workspace.catalogs.get.side_effect = NotFound("no catalog")
    workspace.schemas.get.side_effect = NotFound("no schema")
    workspace.volumes.read.side_effect = NotFound("no volume")
    return workspace


def test_ensure_creates_what_is_missing() -> None:
    workspace = missing(MagicMock())
    client = DatabricksClient(workspace)

    assert client.ensure_catalog("cat", "c") is True
    assert client.ensure_schema("cat", "landing", "s") is True
    assert client.ensure_volume(LANDING, "v") is True

    workspace.catalogs.create.assert_called_once_with("cat", comment="c")
    workspace.schemas.create.assert_called_once_with("landing", "cat", comment="s")
    workspace.volumes.create.assert_called_once_with(
        "cat", "landing", "raw_files", VolumeType.MANAGED, comment="v"
    )


def test_ensure_leaves_existing_objects_alone() -> None:
    workspace = MagicMock()
    client = DatabricksClient(workspace)

    assert client.ensure_catalog("cat") is False
    assert client.ensure_schema("cat", "landing") is False
    assert client.ensure_volume(LANDING) is False

    workspace.schemas.get.assert_called_once_with("cat.landing")
    workspace.volumes.read.assert_called_once_with("cat.landing.raw_files")
    workspace.catalogs.create.assert_not_called()
    workspace.schemas.create.assert_not_called()
    workspace.volumes.create.assert_not_called()
