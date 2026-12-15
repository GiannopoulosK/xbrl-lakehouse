import io
from unittest.mock import MagicMock

import pytest
from databricks.sdk.errors import AlreadyExists, NotFound, ResourceConflict
from databricks.sdk.service.catalog import VolumeType
from databricks.sdk.service.files import DirectoryEntry, DownloadResponse

from xbrl_lakehouse.integrations.databricks.client import DatabricksClient
from xbrl_lakehouse.integrations.databricks.errors import DatabricksResponseError


def missing(*, workspace: MagicMock) -> MagicMock:
    workspace.catalogs.get.side_effect = NotFound("no catalog")
    workspace.schemas.get.side_effect = NotFound("no schema")
    workspace.volumes.read.side_effect = NotFound("no volume")
    return workspace


def test_ensure_creates_what_is_missing() -> None:
    workspace = missing(workspace=MagicMock())
    client = DatabricksClient(workspace=workspace)

    assert client.ensure_catalog(name="cat", comment="c") is True
    assert client.ensure_schema(catalog="cat", name="landing", comment="s") is True
    assert (
        client.ensure_volume(
            catalog="cat", schema="landing", name="raw_files", comment="v"
        )
        is True
    )

    workspace.catalogs.create.assert_called_once_with("cat", comment="c")
    workspace.schemas.create.assert_called_once_with("landing", "cat", comment="s")
    workspace.volumes.create.assert_called_once_with(
        "cat", "landing", "raw_files", VolumeType.MANAGED, comment="v"
    )


def test_ensure_leaves_existing_objects_alone() -> None:
    workspace = MagicMock()
    client = DatabricksClient(workspace=workspace)

    assert client.ensure_catalog(name="cat") is False
    assert client.ensure_schema(catalog="cat", name="landing") is False
    assert (
        client.ensure_volume(catalog="cat", schema="landing", name="raw_files") is False
    )

    workspace.schemas.get.assert_called_once_with("cat.landing")
    workspace.volumes.read.assert_called_once_with("cat.landing.raw_files")
    workspace.catalogs.create.assert_not_called()
    workspace.schemas.create.assert_not_called()
    workspace.volumes.create.assert_not_called()


def test_upload_never_overwrites() -> None:
    workspace = MagicMock()

    DatabricksClient(workspace=workspace).upload_file(
        path="/Volumes/c/s/v/a.json", data=b"data"
    )

    args, kwargs = workspace.files.upload.call_args
    assert args[0] == "/Volumes/c/s/v/a.json"
    assert args[1].read() == b"data"
    assert kwargs == {"overwrite": False}


@pytest.mark.parametrize("error", [AlreadyExists("exists"), ResourceConflict("409")])
def test_upload_to_an_existing_path_raises_file_exists(error: Exception) -> None:
    workspace = MagicMock()
    workspace.files.upload.side_effect = error

    with pytest.raises(FileExistsError, match="a.json"):
        DatabricksClient(workspace=workspace).upload_file(
            path="/Volumes/c/s/v/a.json", data=b"data"
        )


def test_download_reads_the_contents() -> None:
    workspace = MagicMock()
    workspace.files.download.return_value = DownloadResponse(
        contents=io.BytesIO(b"data")
    )

    assert (
        DatabricksClient(workspace=workspace).download_file(path="/Volumes/c/s/v/a")
        == b"data"
    )


def test_download_without_contents_raises() -> None:
    workspace = MagicMock()
    workspace.files.download.return_value = DownloadResponse(contents=None)

    with pytest.raises(DatabricksResponseError, match="no contents"):
        DatabricksClient(workspace=workspace).download_file(path="/Volumes/c/s/v/a")


def test_list_directory_skips_entries_without_a_path() -> None:
    workspace = MagicMock()
    workspace.files.list_directory_contents.return_value = [
        DirectoryEntry(path="/Volumes/c/s/v/edgar", is_directory=True),
        DirectoryEntry(path="/Volumes/c/s/v/a.json", is_directory=False),
        DirectoryEntry(path=None, is_directory=False),
    ]

    assert DatabricksClient(workspace=workspace).list_directory(
        path="/Volumes/c/s/v"
    ) == [
        ("/Volumes/c/s/v/edgar", True),
        ("/Volumes/c/s/v/a.json", False),
    ]


def test_a_missing_directory_is_empty() -> None:
    workspace = MagicMock()
    workspace.files.list_directory_contents.side_effect = NotFound("missing")

    assert (
        DatabricksClient(workspace=workspace).list_directory(path="/Volumes/c/s/v/x")
        == []
    )
