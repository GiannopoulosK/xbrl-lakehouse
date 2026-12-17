from pydantic import Field, HttpUrl
from pydantic_settings import BaseSettings, SettingsConfigDict


class Sp500Settings(BaseSettings):
    """Where the list of members is, read from SP500_* environment variables."""

    model_config = SettingsConfigDict(env_prefix="SP500_", extra="ignore")

    # Wikipedia's list as a CSV, checked daily by its maintainers. CC BY-SA 4.0.
    url: HttpUrl = HttpUrl(
        "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/"
        "data/constituents.csv"
    )
    timeout_seconds: float = Field(default=30.0, gt=0)
