from typing import Protocol

from xbrl_lakehouse.integrations.ecb.schemas import EcbDocument
from xbrl_lakehouse.integrations.sec.schemas import SecDocument
from xbrl_lakehouse.integrations.xbrl_filings.schemas import XbrlFilingsDocument


class EdgarSource(Protocol):
    """The SEC calls the downloader makes. SecClient provides them."""

    def get_submissions(self, *, cik: int) -> SecDocument: ...

    def get_submissions_history_file(self, *, name: str) -> SecDocument: ...

    def get_company_facts(self, *, cik: int) -> SecDocument: ...

    def get_financial_statements(
        self, *, quarter: str, if_modified_since: str | None = None
    ) -> SecDocument | None:
        """A Financial Statement Data Sets quarter; None if not modified since."""
        ...


class EsefSource(Protocol):
    """The filings.xbrl.org calls the ESEF downloader makes. XbrlFilingsClient
    provides them. A get returns None when the file is not modified since."""

    def index_url(self, *, year: int) -> str: ...

    def file_url(self, *, path: str) -> str: ...

    def get_index(
        self, *, year: int, if_modified_since: str | None = None
    ) -> XbrlFilingsDocument | None: ...

    def get_file(
        self, *, path: str, if_modified_since: str | None = None
    ) -> XbrlFilingsDocument | None: ...


class EcbSource(Protocol):
    """The ECB Data Portal calls the rates downloader makes. EcbClient provides
    them. get_year returns None when the file is not modified since."""

    def year_url(self, *, year: int) -> str: ...

    def get_year(
        self, *, year: int, if_modified_since: str | None = None
    ) -> EcbDocument | None: ...


class Storage(Protocol):
    """Where downloaded files go: the landing volume, or a local folder.

    Paths are relative to the storage root, with "/" separators. Writes never
    overwrite an existing file.
    """

    def location(self, *, path: str) -> str:
        """The full location of a relative path, as recorded in the manifest."""
        ...

    def write(self, *, path: str, data: bytes) -> None:
        """Create a new file. Raises FileExistsError if it already exists."""
        ...

    def read(self, *, path: str) -> bytes: ...

    def list_files(self, *, prefix: str) -> list[str]:
        """Relative paths of every file under prefix, recursively. Empty if missing."""
        ...


class VolumeFiles(Protocol):
    """The file operations VolumeStorage needs. DatabricksClient provides them."""

    def upload_file(self, *, path: str, data: bytes) -> None:
        """Create a new file. Raises FileExistsError if it already exists."""
        ...

    def download_file(self, *, path: str) -> bytes: ...

    def list_directory(self, *, path: str) -> list[tuple[str, bool]]: ...
