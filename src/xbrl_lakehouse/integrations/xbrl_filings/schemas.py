from collections.abc import Collection
from datetime import date

from pydantic import BaseModel, ConfigDict, Field

# A filing as filings.xbrl.org identifies it: LEI, period end, report type,
# country and copy number, e.g. 2138001CNF45JP5XZK38-2025-12-31-ESEF-FI-0.
FILING_ID_PATTERN = r"^[A-Z0-9]{20}-\d{4}-\d{2}-\d{2}-[A-Za-z0-9-]+$"


class XbrlFilingsDocument(BaseModel):
    """A file as filings.xbrl.org returned it: raw bytes, parsed later."""

    model_config = ConfigDict(frozen=True)

    url: str
    content: bytes
    last_modified: str | None


class IndexFiling(BaseModel):
    """One filing of an index file, with its entity's LEI: the fields the
    downloader selects on. The landed index keeps every field."""

    model_config = ConfigDict(frozen=True)

    filing_id: str = Field(pattern=FILING_ID_PATTERN)
    lei: str
    period_end: date
    country: str
    published: str | None = None
    date_added: str | None = None
    error_count: int = 0
    # Paths on the site, e.g. /<lei>/2025-12-31/ESEF/FI/0/<name>.json. Null when
    # the filing could not be processed.
    json_url: str | None = None


# The index lists every filing the site holds, not only ESEF ones, and some
# entries are malformed (filing IDs without an LEI, missing fields). The index
# is read loosely; only the filings of the entities asked for are validated.


class _Relation(BaseModel):
    id: str


class _Relationship(BaseModel):
    data: _Relation | None = None


class _FilingRelationships(BaseModel):
    entity: _Relationship | None = None


class _FilingAttributes(BaseModel):
    fxo_id: str | None = None
    period_end: str | None = None
    country: str | None = None
    published: str | None = None
    date_added: str | None = None
    error_count: int | None = None
    json_url: str | None = None


class _Filing(BaseModel):
    attributes: _FilingAttributes
    relationships: _FilingRelationships = Field(default_factory=_FilingRelationships)

    @property
    def entity_id(self) -> str | None:
        entity = self.relationships.entity
        return entity.data.id if entity and entity.data else None


class _EntityAttributes(BaseModel):
    identifier: str | None = None


class _Entity(BaseModel):
    id: str
    attributes: _EntityAttributes


class IndexDocument(BaseModel):
    """The parts of an index file (a JSON:API document, filings with their
    entities included) the downloader reads. Other fields are ignored."""

    data: list[_Filing]
    included: list[_Entity] = Field(default_factory=list)

    def filings(self, *, leis: Collection[str]) -> list[IndexFiling]:
        """The filings of the entities with these LEIs, validated: raises
        ValidationError if one of them is malformed."""
        wanted = {
            e.id: e.attributes.identifier
            for e in self.included
            if e.attributes.identifier in leis
        }
        return [
            IndexFiling.model_validate(
                {
                    "filing_id": f.attributes.fxo_id,
                    "lei": wanted[entity_id],
                    "period_end": f.attributes.period_end,
                    "country": f.attributes.country,
                    "published": f.attributes.published,
                    "date_added": f.attributes.date_added,
                    "error_count": f.attributes.error_count or 0,
                    "json_url": f.attributes.json_url,
                }
            )
            for f in self.data
            if (entity_id := f.entity_id) in wanted
        ]
