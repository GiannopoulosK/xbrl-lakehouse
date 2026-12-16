import io
from unittest.mock import MagicMock

import pytest
from databricks.sdk.errors import AlreadyExists, NotFound, ResourceConflict
from databricks.sdk.service.catalog import VolumeType
from databricks.sdk.service.files import DirectoryEntry, DownloadResponse
from databricks.sdk.service.sql import (
    EndpointInfo,
    ResultData,
    ServiceError,
    StatementResponse,
    StatementState,
    StatementStatus,
)

from xbrl_lakehouse.integrations.databricks.client import DatabricksClient
from xbrl_lakehouse.integrations.databricks.errors import (
    DatabricksResponseError,
    DatabricksSqlError,
)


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


def statement(
    *,
    state: StatementState,
    rows: list[list[str]] | None = None,
    next_chunk: int | None = None,
    error: str | None = None,
) -> StatementResponse:
    return StatementResponse(
        statement_id="st-1",
        status=StatementStatus(
            state=state, error=ServiceError(message=error) if error else None
        ),
        result=ResultData(data_array=rows, next_chunk_index=next_chunk),
    )


def test_execute_sql_waits_for_the_statement_and_reads_every_chunk() -> None:
    workspace = MagicMock()
    execution = workspace.statement_execution
    execution.execute_statement.return_value = statement(state=StatementState.PENDING)
    execution.get_statement.return_value = statement(
        state=StatementState.SUCCEEDED, rows=[["a", "1"]], next_chunk=1
    )
    # A null comes back as None, which the SDK's type for values leaves out.
    execution.get_statement_result_chunk_n.return_value = ResultData.from_dict(
        {"data_array": [["b", None]]}
    )
    sleeps: list[float] = []
    client = DatabricksClient(workspace=workspace, sleep=sleeps.append)

    rows = client.execute_sql(warehouse_id="wh", statement="select 1")

    assert rows == [["a", "1"], ["b", None]]
    execution.execute_statement.assert_called_once_with(
        statement="select 1", warehouse_id="wh", wait_timeout="30s"
    )
    execution.get_statement_result_chunk_n.assert_called_once_with("st-1", 1)
    assert sleeps == [DatabricksClient.SQL_POLL_SECONDS]


def test_execute_sql_raises_when_the_statement_fails() -> None:
    workspace = MagicMock()
    workspace.statement_execution.execute_statement.return_value = statement(
        state=StatementState.FAILED, error="TABLE_OR_VIEW_NOT_FOUND"
    )
    client = DatabricksClient(workspace=workspace)

    with pytest.raises(DatabricksSqlError, match="TABLE_OR_VIEW_NOT_FOUND"):
        client.execute_sql(warehouse_id="wh", statement="select * from missing")


def test_warehouse_id_by_name() -> None:
    workspace = MagicMock()
    workspace.warehouses.list.return_value = [
        EndpointInfo(id="w1", name="Other"),
        EndpointInfo(id="w2", name="Serverless Starter Warehouse"),
    ]
    client = DatabricksClient(workspace=workspace)

    assert client.warehouse_id(name="Serverless Starter Warehouse") == "w2"
    with pytest.raises(DatabricksResponseError, match="no SQL warehouse"):
        client.warehouse_id(name="Missing")
