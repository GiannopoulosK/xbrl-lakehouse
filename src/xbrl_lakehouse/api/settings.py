from pydantic import Field, NonNegativeInt
from pydantic_settings import BaseSettings, SettingsConfigDict


class ApiSettings(BaseSettings):
    """Where the API reads Gold, from XBRL_API_* environment variables or .env.
    `make api` sets them from the bundle target."""

    model_config = SettingsConfigDict(
        env_prefix="XBRL_API_", env_file=".env", extra="ignore"
    )

    # The names go into SQL as identifiers, which cannot be bound as parameters.
    catalog: str = Field(default="xbrl_lakehouse", pattern=r"^\w+$")
    gold_schema: str = Field(pattern=r"^\w+$")
    warehouse_id: str = Field(pattern=r"^\w+$")
    # Gold changes only when the pipeline runs.
    cache_seconds: NonNegativeInt = 300

    @property
    def gold(self) -> str:
        """The Gold schema as SQL names it."""
        return f"`{self.catalog}`.`{self.gold_schema}`"
