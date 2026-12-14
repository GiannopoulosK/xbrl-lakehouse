from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class DatabricksSettings(BaseSettings):
    """Workspace credentials, read from DATABRICKS_* environment variables or .env."""

    model_config = SettingsConfigDict(
        env_prefix="DATABRICKS_", env_file=".env", extra="ignore"
    )

    host: str
    token: SecretStr
