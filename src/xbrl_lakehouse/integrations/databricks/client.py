import io

from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import NotFound

from xbrl_lakehouse.integrations.databricks.settings import DatabricksSettings


class DatabricksClient:
    def __init__(self, workspace: WorkspaceClient) -> None:
        self._workspace = workspace

    @classmethod
    def from_settings(cls, settings: DatabricksSettings) -> "DatabricksClient":
        # Passing host and token explicitly stops the SDK from falling back to
        # ~/.databrickscfg or other ambient credentials.
        return cls(
            WorkspaceClient(host=settings.host, token=settings.token.get_secret_value())
        )

    def upload_file(self, path: str, data: bytes) -> None:
        """Write a new file. Fails if the path already exists: nothing is overwritten."""
        self._workspace.files.upload(path, io.BytesIO(data), overwrite=False)

    def download_file(self, path: str) -> bytes:
        response = self._workspace.files.download(path)
        if response.contents is None:
            return b""
        with response.contents as contents:
            return contents.read()

    def list_directory(self, path: str) -> list[tuple[str, bool]]:
        """(path, is_directory) for each entry. A missing directory is empty."""
        try:
            return [
                (entry.path, bool(entry.is_directory))
                for entry in self._workspace.files.list_directory_contents(path)
                if entry.path is not None
            ]
        except NotFound:
            return []
