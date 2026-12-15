from pathlib import Path

from xbrl_lakehouse.ingest.protocols import VolumeFiles


class LocalStorage:
    def __init__(self, *, root: Path) -> None:
        self._root = root

    def location(self, *, path: str) -> str:
        return str(self._root / path)

    def write(self, *, path: str, data: bytes) -> None:
        target = self._root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as f:
            f.write(data)

    def read(self, *, path: str) -> bytes:
        return (self._root / path).read_bytes()

    def list_files(self, *, prefix: str) -> list[str]:
        base = self._root / prefix
        if not base.is_dir():
            return []
        return sorted(
            p.relative_to(self._root).as_posix() for p in base.rglob("*") if p.is_file()
        )


class VolumeStorage:
    def __init__(self, *, client: VolumeFiles, root: str) -> None:
        self._client = client
        self._root = root.rstrip("/")

    def location(self, *, path: str) -> str:
        return f"{self._root}/{path}"

    def write(self, *, path: str, data: bytes) -> None:
        self._client.upload_file(path=self.location(path=path), data=data)

    def read(self, *, path: str) -> bytes:
        return self._client.download_file(path=self.location(path=path))

    def list_files(self, *, prefix: str) -> list[str]:
        files: list[str] = []
        pending = [self.location(path=prefix)]
        while pending:
            for path, is_directory in self._client.list_directory(path=pending.pop()):
                if is_directory:
                    pending.append(path.rstrip("/"))
                else:
                    files.append(path.removeprefix(self._root + "/"))
        return sorted(files)
