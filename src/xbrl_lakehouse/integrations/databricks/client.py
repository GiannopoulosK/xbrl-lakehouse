import io

from databricks.sdk import WorkspaceClient
from databricks.sdk.errors import NotFound
from databricks.sdk.service.catalog import VolumeType

from xbrl_lakehouse.integrations.databricks.schemas import VolumePath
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

    def ensure_catalog(self, name: str, comment: str | None = None) -> bool:
        """Create the catalog unless it exists. True if it was created."""
        try:
            self._workspace.catalogs.get(name)
            return False
        except NotFound:
            self._workspace.catalogs.create(name, comment=comment)
            return True

    def ensure_schema(
        self, catalog: str, name: str, comment: str | None = None
    ) -> bool:
        """Create the schema unless it exists. True if it was created."""
        try:
            self._workspace.schemas.get(f"{catalog}.{name}")
            return False
        except NotFound:
            self._workspace.schemas.create(name, catalog, comment=comment)
            return True

    def ensure_volume(self, volume: VolumePath, comment: str | None = None) -> bool:
        """Create a managed volume unless it exists. True if it was created."""
        try:
            self._workspace.volumes.read(
                f"{volume.catalog}.{volume.schema_name}.{volume.volume}"
            )
            return False
        except NotFound:
            self._workspace.volumes.create(
                volume.catalog,
                volume.schema_name,
                volume.volume,
                VolumeType.MANAGED,
                comment=comment,
            )
            return True
