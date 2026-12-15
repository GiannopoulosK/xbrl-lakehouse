import re
from typing import ClassVar

from pydantic import BaseModel, ConfigDict


class VolumePath(BaseModel):
    """A Unity Catalog volume, as in /Volumes/<catalog>/<schema>/<volume>."""

    model_config = ConfigDict(frozen=True)

    PATTERN: ClassVar[re.Pattern[str]] = re.compile(
        r"^/Volumes/(?P<catalog>[^/]+)/(?P<schema>[^/]+)/(?P<volume>[^/]+)/?$"
    )

    catalog: str
    schema_name: str
    volume: str

    @classmethod
    def parse(cls, *, path: str) -> "VolumePath":
        """The volume at the root of path. Paths inside a volume are refused."""
        match = cls.PATTERN.match(path)
        if match is None:
            raise ValueError(f"not a volume root: {path!r}")
        return cls(
            catalog=match["catalog"],
            schema_name=match["schema"],
            volume=match["volume"],
        )

    @property
    def path(self) -> str:
        return f"/Volumes/{self.catalog}/{self.schema_name}/{self.volume}"
