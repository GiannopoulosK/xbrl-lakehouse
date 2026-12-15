from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from xbrl_lakehouse.integrations.databricks.schemas import VolumePath


class IngestSettings(BaseSettings):
    """The landing volume, read from XBRL_* environment variables or .env.

    Shared by xbrl-ingest and the scripts (bootstrap_workspace, freeze_fixtures,
    shell). The Databricks jobs get the same path from the bundle's landing_root
    variable, which must match.
    """

    model_config = SettingsConfigDict(
        env_prefix="XBRL_", env_file=".env", extra="ignore"
    )

    landing_root: str = "/Volumes/xbrl_lakehouse/landing/raw_files"

    @field_validator("landing_root")
    @classmethod
    def _volume_root(cls, value: str) -> str:
        return cls.parse_landing_root(value)

    @staticmethod
    def parse_landing_root(value: str, /) -> str:
        """The root of a Unity Catalog volume, /Volumes/<catalog>/<schema>/<volume>,
        without a trailing slash. Raises ValueError for anything else.

        Positional only: argparse calls it as a `type`."""
        return VolumePath.parse(path=value).path
