from pydantic import Field, HttpUrl, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class SecSettings(BaseSettings):
    """SEC EDGAR access settings, read from SEC_* environment variables or .env."""

    model_config = SettingsConfigDict(
        env_prefix="SEC_", env_file=".env", extra="ignore"
    )

    # SEC fair-access rules require a User-Agent that names the requester and
    # gives a contact email, for example "xbrl-lakehouse jane@example.com".
    user_agent: str
    base_url: HttpUrl = HttpUrl("https://data.sec.gov")
    # Bulk files such as the Financial Statement Data Sets are on www.sec.gov.
    files_base_url: HttpUrl = HttpUrl("https://www.sec.gov")
    # The SEC allows at most 10 requests per second.
    max_requests_per_second: float = Field(default=5.0, gt=0, le=10)
    timeout_seconds: float = Field(default=60.0, gt=0)
    max_retries: int = Field(default=4, ge=0)

    @field_validator("user_agent")
    @classmethod
    def _check_user_agent(cls, value: str) -> str:
        value = value.strip()
        if "@" not in value or " " not in value:
            raise ValueError(
                "SEC_USER_AGENT must name the requester and give a contact email, "
                "for example 'xbrl-lakehouse jane@example.com'"
            )
        return value
