from pydantic import Field, HttpUrl
from pydantic_settings import BaseSettings, SettingsConfigDict


class EcbSettings(BaseSettings):
    """ECB Data Portal access settings, read from ECB_* environment variables or
    .env. The portal is public: no key, and no contact details are sent."""

    model_config = SettingsConfigDict(
        env_prefix="ECB_", env_file=".env", extra="ignore"
    )

    # The EXR (exchange rates) dataset of the portal's SDMX REST API.
    base_url: HttpUrl = HttpUrl("https://data-api.ecb.europa.eu/service/data/EXR")
    user_agent: str = "xbrl-lakehouse"
    max_requests_per_second: float = Field(default=2.0, gt=0, le=5)
    timeout_seconds: float = Field(default=60.0, gt=0)
    max_retries: int = Field(default=4, ge=0)
    # The euro reference rates start on 4 January 1999.
    first_year: int = Field(default=1999, ge=1999)
