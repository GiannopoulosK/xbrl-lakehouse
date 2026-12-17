from pathlib import Path
from typing import Self

from pydantic import Field, NonNegativeInt, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class ApiSettings(BaseSettings):
    """Where the API reads Gold, from XBRL_API_* environment variables or .env: the
    SQL warehouse (`make api` sets it from the bundle target), or the copy in
    Postgres (the deployed site, ADR 22)."""

    model_config = SettingsConfigDict(
        env_prefix="XBRL_API_", env_file=".env", extra="ignore"
    )

    database_url: SecretStr | None = None
    warehouse_id: str | None = Field(default=None, pattern=r"^\w+$")
    # The names go into SQL as identifiers, which cannot be bound as parameters.
    catalog: str = Field(default="xbrl_lakehouse", pattern=r"^\w+$")
    gold_schema: str = Field(default="gold", pattern=r"^\w+$")
    # Gold changes only when the pipeline runs.
    cache_seconds: NonNegativeInt = 300
    # The built web app (web/dist). If set, it is served at / and the API at /api.
    web_dir: Path | None = None

    @model_validator(mode="after")
    def one_source(self) -> Self:
        if (self.database_url is None) == (self.warehouse_id is None):
            raise ValueError(
                "set one of XBRL_API_DATABASE_URL and XBRL_API_WAREHOUSE_ID"
            )
        return self

    @property
    def gold(self) -> str:
        """The Gold schema as SQL names it."""
        if self.database_url is not None:
            return self.gold_schema
        return f"`{self.catalog}`.`{self.gold_schema}`"
