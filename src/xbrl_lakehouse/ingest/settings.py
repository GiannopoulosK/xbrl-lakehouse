from pydantic_settings import BaseSettings, SettingsConfigDict


class IngestSettings(BaseSettings):
    """Downloader settings, read from XBRL_* environment variables or .env."""

    model_config = SettingsConfigDict(
        env_prefix="XBRL_", env_file=".env", extra="ignore"
    )

    landing_root: str = "/Volumes/xbrl_lakehouse/landing/raw_files"
