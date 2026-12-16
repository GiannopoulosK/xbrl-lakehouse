from pydantic import BaseModel, ConfigDict


class EcbDocument(BaseModel):
    """A file as the ECB Data Portal returned it: raw bytes, parsed in Silver."""

    model_config = ConfigDict(frozen=True)

    url: str
    content: bytes
    last_modified: str | None
