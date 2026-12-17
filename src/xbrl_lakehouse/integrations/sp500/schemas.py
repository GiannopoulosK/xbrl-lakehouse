import re

from pydantic import BaseModel, ConfigDict, Field, PositiveInt


class IndexMember(BaseModel):
    """A row of the list: one share class of a company in the S&P 500."""

    model_config = ConfigDict(frozen=True)

    ticker: str = Field(alias="Symbol", min_length=1)
    listed_name: str = Field(alias="Security", min_length=1)
    cik: PositiveInt = Field(alias="CIK")

    @property
    def name(self) -> str:
        """The name as it is read: the list files it under its main word, as in
        "Home Depot (The)" and "Lilly (Eli)", and adds the share class."""
        match = re.fullmatch(r"(.+?) \(([^)]+)\)", self.listed_name)
        if match is None:
            return self.listed_name
        main, bracket = match.groups()
        return str(main) if bracket.startswith("Class ") else f"{bracket} {main}"
