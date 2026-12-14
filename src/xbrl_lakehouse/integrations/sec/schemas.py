from pydantic import BaseModel, ConfigDict


class SecDocument(BaseModel):
    model_config = ConfigDict(frozen=True)

    url: str
    content: bytes
    last_modified: str | None
