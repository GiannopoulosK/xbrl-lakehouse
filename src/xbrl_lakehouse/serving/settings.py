from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class SyncSettings(BaseSettings):
    """Where make sync writes, from XBRL_SYNC_DATABASE_URL or .env."""

    model_config = SettingsConfigDict(
        env_prefix="XBRL_SYNC_", env_file=".env", extra="ignore"
    )

    database_url: SecretStr
