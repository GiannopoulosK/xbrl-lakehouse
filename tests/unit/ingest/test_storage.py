from pathlib import Path

import pytest

from xbrl_lakehouse.ingest.storage import LocalStorage, VolumeStorage

ROOT = "/Volumes/cat/landing/raw_files"


class FakeVolume:
    """An in-memory volume with the DatabricksClient file operations."""

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}

    def upload_file(self, *, path: str, data: bytes) -> None:
        if path in self.files:
            raise FileExistsError(path)
        self.files[path] = data

    def download_file(self, *, path: str) -> bytes:
        return self.files[path]

    def list_directory(self, *, path: str) -> list[tuple[str, bool]]:
        prefix = path.rstrip("/") + "/"
        entries: set[tuple[str, bool]] = set()
        for file in self.files:
            if file.startswith(prefix):
                head, _, rest = file.removeprefix(prefix).partition("/")
                entries.add((prefix + head, bool(rest)))
        return sorted(entries)


def test_local_storage_round_trip_and_listing(tmp_path: Path) -> None:
    storage = LocalStorage(root=tmp_path)

    storage.write(path="edgar/2026-12-14/run/a.json", data=b"a")
    storage.write(path="edgar/2026-12-14/run/b.json", data=b"b")
    storage.write(path="manifests/2026-12-14/run.jsonl", data=b"{}")

    assert storage.read(path="edgar/2026-12-14/run/a.json") == b"a"
    assert storage.list_files(prefix="edgar") == [
        "edgar/2026-12-14/run/a.json",
        "edgar/2026-12-14/run/b.json",
    ]
    assert storage.list_files(prefix="missing") == []
    assert storage.location(path="x.json") == str(tmp_path / "x.json")


def test_local_storage_never_overwrites(tmp_path: Path) -> None:
    storage = LocalStorage(root=tmp_path)
    storage.write(path="a.json", data=b"first")

    with pytest.raises(FileExistsError):
        storage.write(path="a.json", data=b"second")
    assert storage.read(path="a.json") == b"first"


def test_volume_storage_walks_directories_and_returns_relative_paths() -> None:
    volume = FakeVolume()
    storage = VolumeStorage(client=volume, root=ROOT + "/")

    storage.write(path="manifests/2026-12-13/r1.jsonl", data=b"1")
    storage.write(path="manifests/2026-12-14/r2.jsonl", data=b"2")
    storage.write(path="edgar/2026-12-14/r2/a.json", data=b"a")

    assert f"{ROOT}/manifests/2026-12-13/r1.jsonl" in volume.files
    assert storage.list_files(prefix="manifests") == [
        "manifests/2026-12-13/r1.jsonl",
        "manifests/2026-12-14/r2.jsonl",
    ]
    assert storage.read(path="edgar/2026-12-14/r2/a.json") == b"a"
    assert storage.list_files(prefix="missing") == []
