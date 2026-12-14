from pathlib import Path
from typing import Protocol


class Storage(Protocol):
    """Where downloaded files go: the landing volume, or a local folder.

    Paths are relative to the storage root, with "/" separators. Writes never
    overwrite an existing file.
    """

    def location(self, path: str) -> str:
        """The full location of a relative path, as recorded in the manifest."""
        ...

    def write(self, path: str, data: bytes) -> None:
        """Create a new file. Raises if it already exists."""
        ...

    def read(self, path: str) -> bytes: ...

    def list_files(self, prefix: str) -> list[str]:
        """Relative paths of every file under prefix, recursively. Empty if missing."""
        ...


class LocalStorage:
    def __init__(self, root: Path) -> None:
        self._root = root

    def location(self, path: str) -> str:
        return str(self._root / path)

    def write(self, path: str, data: bytes) -> None:
        target = self._root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as f:
            f.write(data)

    def read(self, path: str) -> bytes:
        return (self._root / path).read_bytes()

    def list_files(self, prefix: str) -> list[str]:
        base = self._root / prefix
        if not base.is_dir():
            return []
        return sorted(
            p.relative_to(self._root).as_posix() for p in base.rglob("*") if p.is_file()
        )


class VolumeFiles(Protocol):
    """The file operations VolumeStorage needs. DatabricksClient provides them."""

    def upload_file(self, path: str, data: bytes) -> None: ...

    def download_file(self, path: str) -> bytes: ...

    def list_directory(self, path: str) -> list[tuple[str, bool]]: ...


class VolumeStorage:
    def __init__(self, client: VolumeFiles, root: str) -> None:
        self._client = client
        self._root = root.rstrip("/")

    def location(self, path: str) -> str:
        return f"{self._root}/{path}"

    def write(self, path: str, data: bytes) -> None:
        self._client.upload_file(self.location(path), data)

    def read(self, path: str) -> bytes:
        return self._client.download_file(self.location(path))

    def list_files(self, prefix: str) -> list[str]:
        files: list[str] = []
        pending = [self.location(prefix)]
        while pending:
            for path, is_directory in self._client.list_directory(pending.pop()):
                if is_directory:
                    pending.append(path.rstrip("/"))
                else:
                    files.append(path.removeprefix(self._root + "/"))
        return sorted(files)
