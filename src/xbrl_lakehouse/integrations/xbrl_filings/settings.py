from pydantic import AliasChoices, Field, HttpUrl, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class XbrlFilingsSettings(BaseSettings):
    """filings.xbrl.org access settings, read from XBRL_FILINGS_* environment
    variables or .env."""

    model_config = SettingsConfigDict(
        env_prefix="XBRL_FILINGS_", env_file=".env", extra="ignore"
    )

    # The site asks routine users for a User-Agent with a contact email. The SEC
    # one serves, so it is used unless XBRL_FILINGS_USER_AGENT is set.
    user_agent: str = Field(
        validation_alias=AliasChoices("XBRL_FILINGS_USER_AGENT", "SEC_USER_AGENT")
    )
    base_url: HttpUrl = HttpUrl("https://filings.xbrl.org")
    # No published limit; kept low, as the site is free and can be slow.
    max_requests_per_second: float = Field(default=2.0, gt=0, le=5)
    timeout_seconds: float = Field(default=120.0, gt=0)
    max_retries: int = Field(default=4, ge=0)
    # ESEF reporting began with financial years ending in 2020.
    first_index_year: int = Field(default=2020, ge=2019)

    @field_validator("user_agent")
    @classmethod
    def _check_user_agent(cls, value: str) -> str:
        value = value.strip()
        if "@" not in value or " " not in value:
            raise ValueError(
                "the User-Agent must name the requester and give a contact email, "
                "for example 'xbrl-lakehouse jane@example.com'"
            )
        return value
