import io
import time
from collections.abc import Callable

from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import NotFound, ResourceConflict
from databricks.sdk.service.catalog import VolumeType
from databricks.sdk.service.sql import StatementResponse, StatementState

from xbrl_lakehouse.integrations.databricks.errors import (
    DatabricksResponseError,
    DatabricksSqlError,
)
from xbrl_lakehouse.integrations.databricks.settings import DatabricksSettings


class DatabricksClient:
    # How long execute_sql waits in one request, and between status checks after.
    SQL_WAIT = "30s"
    SQL_POLL_SECONDS = 5.0

    def __init__(
        self,
        *,
        workspace: WorkspaceClient,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._workspace = workspace
        self._sleep = sleep

    @classmethod
    def from_settings(cls, *, settings: DatabricksSettings) -> "DatabricksClient":
        # Passing host and token explicitly stops the SDK from falling back to
        # ~/.databrickscfg or other ambient credentials.
        return cls(
            workspace=WorkspaceClient(
                host=settings.host, token=settings.token.get_secret_value()
            )
        )

    def upload_file(self, *, path: str, data: bytes) -> None:
        """Write a new file. Raises FileExistsError if the path already exists:
        nothing is overwritten."""
        try:
            self._workspace.files.upload(path, io.BytesIO(data), overwrite=False)
        except ResourceConflict as exc:
            raise FileExistsError(f"{path} already exists") from exc

    def download_file(self, *, path: str) -> bytes:
        response = self._workspace.files.download(path)
        if response.contents is None:
            # Returning b"" would hide the failure: a manifest read would look like
            # a manifest with no records, and the next run would upload everything.
            raise DatabricksResponseError(f"download of {path} returned no contents")
        with response.contents as contents:
            return contents.read()

    def list_directory(self, *, path: str) -> list[tuple[str, bool]]:
        """(path, is_directory) for each entry. A missing directory is empty."""
        try:
            return [
                (entry.path, bool(entry.is_directory))
                for entry in self._workspace.files.list_directory_contents(path)
                if entry.path is not None
            ]
        except NotFound:
            return []

    def ensure_catalog(self, *, name: str, comment: str | None = None) -> bool:
        """Create the catalog unless it exists. True if it was created."""
        try:
            self._workspace.catalogs.get(name)
            return False
        except NotFound:
            self._workspace.catalogs.create(name, comment=comment)
            return True

    def ensure_schema(
        self, *, catalog: str, name: str, comment: str | None = None
    ) -> bool:
        """Create the schema unless it exists. True if it was created."""
        try:
            self._workspace.schemas.get(f"{catalog}.{name}")
            return False
        except NotFound:
            self._workspace.schemas.create(name, catalog, comment=comment)
            return True

    def ensure_volume(
        self, *, catalog: str, schema: str, name: str, comment: str | None = None
    ) -> bool:
        """Create a managed volume unless it exists. True if it was created."""
        try:
            self._workspace.volumes.read(f"{catalog}.{schema}.{name}")
            return False
        except NotFound:
            self._workspace.volumes.create(
                catalog, schema, name, VolumeType.MANAGED, comment=comment
            )
            return True

    def warehouse_id(self, *, name: str) -> str:
        """The ID of the SQL warehouse with this name."""
        for warehouse in self._workspace.warehouses.list():
            if warehouse.name == name and warehouse.id:
                return warehouse.id
        raise DatabricksResponseError(f"no SQL warehouse named {name!r}")

    def execute_sql(
        self, *, warehouse_id: str, statement: str
    ) -> list[list[str | None]]:
        """Run one statement on a SQL warehouse and return its rows, every value
        as text (or None for null). Waits until it finishes; raises
        DatabricksSqlError if it fails or is cancelled."""
        execution = self._workspace.statement_execution
        response = execution.execute_statement(
            statement=statement, warehouse_id=warehouse_id, wait_timeout=self.SQL_WAIT
        )
        while self._state(response=response) in (
            StatementState.PENDING,
            StatementState.RUNNING,
        ):
            self._sleep(self.SQL_POLL_SECONDS)
            if response.statement_id is None:
                raise DatabricksResponseError("a running statement has no ID")
            response = execution.get_statement(response.statement_id)
        state = self._state(response=response)
        if state is not StatementState.SUCCEEDED:
            error = response.status.error if response.status else None
            message = error.message if error and error.message else "no message"
            raise DatabricksSqlError(f"statement {state}: {message}")
        result = response.result
        rows = self._rows(data=result.data_array if result else None)
        while result is not None and result.next_chunk_index is not None:
            if response.statement_id is None:
                raise DatabricksResponseError("a chunked result has no statement ID")
            result = execution.get_statement_result_chunk_n(
                response.statement_id, result.next_chunk_index
            )
            rows += self._rows(data=result.data_array)
        return rows

    @staticmethod
    def _rows(*, data: list[list[str]] | None) -> list[list[str | None]]:
        """The rows of a result. The SDK types values as text, but a null is
        None."""
        rows: list[list[str | None]] = []
        for row in data or []:
            values: list[str | None] = list(row)
            rows.append(values)
        return rows

    @staticmethod
    def _state(*, response: StatementResponse) -> StatementState | None:
        return response.status.state if response.status else None
