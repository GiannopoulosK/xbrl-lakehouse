from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator

from xbrl_lakehouse.bronze.tables import (
    ECB_EXR,
    EDGAR_COMPANYFACTS,
    EDGAR_FSDS,
    EDGAR_SUBMISSIONS,
    ESEF_INDEX,
    ESEF_XBRL_JSON,
    INGEST_MANIFEST,
)
from xbrl_lakehouse.common.landing import LandingLayout
from xbrl_lakehouse.common.schemas import (
    EcbDataset,
    EdgarDataset,
    EsefDataset,
    Source,
)
from xbrl_lakehouse.common.tables import TableDefinition
from xbrl_lakehouse.integrations.databricks.schemas import VolumePath
from xbrl_lakehouse.quality.tables import DQ_RESULTS


class FileKind(StrEnum):
    """How a stream reads its files."""

    # JSON Lines with an explicit schema and a rescue column.
    MANIFEST = "manifest"
    # Whole files, unparsed (binaryFile), the entity from the file name.
    EDGAR_FILE = "edgar_file"
    ESEF_FILE = "esef_file"
    ECB_FILE = "ecb_file"


class BronzeStream(BaseModel):
    """One Auto Loader stream: files matching a glob under the landing root, into
    one table, named like the stream."""

    model_config = ConfigDict(frozen=True, arbitrary_types_allowed=True)

    definition: TableDefinition
    glob: str
    table: str
    kind: FileKind

    @property
    def name(self) -> str:
        return self.definition.name


class BronzeConfig(BaseModel):
    """Where the Bronze job reads from and writes to. The bundle passes these, so
    each target writes to its own schemas but reads the shared landing volume."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    catalog: str = Field(min_length=1)
    bronze_schema: str = Field(min_length=1)
    ops_schema: str = Field(min_length=1)
    # The volume the downloader writes to: a volume root, as XBRL_LANDING_ROOT.
    landing_root: str
    checkpoint_root: str = Field(pattern=r"^/Volumes/[^/]+/[^/]+/[^/]+")
    # Job run ID, recorded with the quality results in ops.dq_results.
    run_id: str = Field(min_length=1)

    def table(self, *, schema: str, definition: TableDefinition) -> str:
        return f"{self.catalog}.{schema}.{definition.name}"

    @field_validator("landing_root")
    @classmethod
    def _volume_root(cls, value: str) -> str:
        return VolumePath.parse(path=value).path

    @property
    def dq_results(self) -> str:
        return self.table(schema=self.ops_schema, definition=DQ_RESULTS)

    def source(self, *, glob: str) -> str:
        return f"{self.landing_root}/{glob}"

    def checkpoint(self, *, stream: BronzeStream) -> str:
        return f"{self.checkpoint_root.rstrip('/')}/bronze/{stream.name}"

    @property
    def companyfacts(self) -> BronzeStream:
        return BronzeStream(
            definition=EDGAR_COMPANYFACTS,
            glob=LandingLayout.file_glob(
                source=Source.EDGAR, dataset=EdgarDataset.COMPANYFACTS
            ),
            table=self.table(schema=self.bronze_schema, definition=EDGAR_COMPANYFACTS),
            kind=FileKind.EDGAR_FILE,
        )

    @property
    def submissions(self) -> BronzeStream:
        # Matches submissions_ and submissions_history_ files: one table, told
        # apart by the dataset column.
        return BronzeStream(
            definition=EDGAR_SUBMISSIONS,
            glob=LandingLayout.file_glob(
                source=Source.EDGAR, dataset=EdgarDataset.SUBMISSIONS
            ),
            table=self.table(schema=self.bronze_schema, definition=EDGAR_SUBMISSIONS),
            kind=FileKind.EDGAR_FILE,
        )

    @property
    def esef_index(self) -> BronzeStream:
        return BronzeStream(
            definition=ESEF_INDEX,
            glob=LandingLayout.file_glob(source=Source.ESEF, dataset=EsefDataset.INDEX),
            table=self.table(schema=self.bronze_schema, definition=ESEF_INDEX),
            kind=FileKind.ESEF_FILE,
        )

    @property
    def esef_xbrl_json(self) -> BronzeStream:
        return BronzeStream(
            definition=ESEF_XBRL_JSON,
            glob=LandingLayout.file_glob(
                source=Source.ESEF, dataset=EsefDataset.XBRL_JSON
            ),
            table=self.table(schema=self.bronze_schema, definition=ESEF_XBRL_JSON),
            kind=FileKind.ESEF_FILE,
        )

    @property
    def ecb_exr(self) -> BronzeStream:
        return BronzeStream(
            definition=ECB_EXR,
            glob=LandingLayout.file_glob(
                source=Source.ECB, dataset=EcbDataset.EXR, extension="csv"
            ),
            table=self.table(schema=self.bronze_schema, definition=ECB_EXR),
            kind=FileKind.ECB_FILE,
        )

    @property
    def manifest(self) -> BronzeStream:
        return BronzeStream(
            definition=INGEST_MANIFEST,
            glob=LandingLayout.MANIFEST_GLOB,
            table=self.table(schema=self.ops_schema, definition=INGEST_MANIFEST),
            kind=FileKind.MANIFEST,
        )

    @property
    def fsds_table(self) -> str:
        """Financial Statement Data Sets lines, loaded in batch after the streams."""
        return self.table(schema=self.bronze_schema, definition=EDGAR_FSDS)

    @property
    def streams(self) -> tuple[BronzeStream, ...]:
        """Every stream, in load order: the manifest first, so the files a run
        lands are never in Bronze before the manifest that lists them."""
        return (
            self.manifest,
            self.companyfacts,
            self.submissions,
            self.esef_index,
            self.esef_xbrl_json,
            self.ecb_exr,
        )

    @property
    def file_streams(self) -> tuple[BronzeStream, ...]:
        """The streams of landed files, whole (every one but the manifest)."""
        return tuple(s for s in self.streams if s.kind is not FileKind.MANIFEST)


class BronzeResult(BaseModel):
    """Rows each stream appended in one run, by stream name, and the data sets
    lines as edgar_fsds."""

    rows: dict[str, int] = Field(default_factory=dict)
