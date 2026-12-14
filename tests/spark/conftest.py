from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pyspark.sql import SparkSession

from xbrl_lakehouse.common.schemas import Universe
from xbrl_lakehouse.ingest.schemas import IngestResult, IngestRun
from xbrl_lakehouse.ingest.service import EdgarIngestionService
from xbrl_lakehouse.ingest.storage import LocalStorage
from xbrl_lakehouse.integrations.sec.client import SecClient
from xbrl_lakehouse.integrations.sec.errors import SecNotFoundError
from xbrl_lakehouse.integrations.sec.schemas import SecDocument

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "edgar"
RUN = IngestRun(
    run_id="20261214T142743Z-fixture1",
    started_at=datetime(2026, 12, 14, 14, 27, 43, tzinfo=UTC),
)


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if Path(item.path).is_relative_to(Path(__file__).parent):
            item.add_marker(pytest.mark.spark)


class FixtureSec:
    """Serves the frozen EDGAR fixtures under their real URLs. A history file that
    was not frozen is a 404, which the downloader records and moves past."""

    BASE_URL = "https://data.sec.gov"

    def get_submissions(self, cik: int) -> SecDocument:
        name = f"CIK{SecClient.format_cik(cik)}.json"
        return self._get(f"submissions_{name}", f"/submissions/{name}")

    def get_submissions_file(self, name: str) -> SecDocument:
        return self._get(f"submissions_history_{name}", f"/submissions/{name}")

    def get_company_facts(self, cik: int) -> SecDocument:
        name = f"CIK{SecClient.format_cik(cik)}.json"
        return self._get(f"companyfacts_{name}", f"/api/xbrl/companyfacts/{name}")

    def _get(self, fixture: str, path: str) -> SecDocument:
        file = FIXTURES / fixture
        if not file.exists():
            raise SecNotFoundError(path)
        return SecDocument(
            url=self.BASE_URL + path, content=file.read_bytes(), last_modified=None
        )


class Landing:
    """A landing folder filled by the real downloader from the fixtures."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def ingest(self, run: IngestRun) -> IngestResult:
        companies = Universe.load().companies_for(EdgarIngestionService.SOURCE)
        service = EdgarIngestionService(FixtureSec(), LocalStorage(self.root), run)
        return service.ingest(companies)


@pytest.fixture(scope="session")
def spark(tmp_path_factory: pytest.TempPathFactory) -> Iterator[SparkSession]:
    # Matches serverless where it matters: ANSI mode on, UTC session time zone.
    session = (
        SparkSession.builder.master("local[1]")
        .appName("xbrl-lakehouse-tests")
        .config("spark.ui.enabled", "false")
        .config("spark.sql.shuffle.partitions", "1")
        .config("spark.sql.ansi.enabled", "true")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.warehouse.dir", str(tmp_path_factory.mktemp("warehouse")))
        .getOrCreate()
    )
    session.sparkContext.setLogLevel("ERROR")
    yield session
    session.stop()


@pytest.fixture(scope="session")
def landing(tmp_path_factory: pytest.TempPathFactory) -> Landing:
    """One downloader run over every fixture company. Shared and read only: tests
    that add files make their own Landing."""
    landed = Landing(tmp_path_factory.mktemp("landing"))
    landed.ingest(RUN)
    return landed
