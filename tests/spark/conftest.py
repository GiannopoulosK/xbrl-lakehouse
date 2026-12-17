import json
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from delta import configure_spark_with_delta_pip
from pyspark.sql import DataFrame, SparkSession, functions as sf
from pyspark.sql.types import StructType

from xbrl_lakehouse.bronze.financial_statements import FinancialStatementsLoader
from xbrl_lakehouse.bronze.service import BronzeLoader
from xbrl_lakehouse.bronze.spark_schemas import MANIFEST_SCHEMA
from xbrl_lakehouse.common.landing import LandingLayout
from xbrl_lakehouse.common.schemas import EdgarDataset, Source, Universe
from xbrl_lakehouse.common.tables import TableDefinition
from xbrl_lakehouse.ingest.ecb_service import EcbIngestionService
from xbrl_lakehouse.ingest.esef_service import EsefIngestionService
from xbrl_lakehouse.ingest.schemas import IngestResult, IngestRun
from xbrl_lakehouse.ingest.service import EdgarIngestionService
from xbrl_lakehouse.ingest.storage import LocalStorage
from xbrl_lakehouse.integrations.ecb.errors import EcbNoDataError
from xbrl_lakehouse.integrations.ecb.schemas import EcbDocument
from xbrl_lakehouse.integrations.sec.errors import SecNotFoundError
from xbrl_lakehouse.integrations.sec.schemas import SecDocument
from xbrl_lakehouse.integrations.sec.service import SecService
from xbrl_lakehouse.integrations.xbrl_filings.errors import XbrlFilingsNotFoundError
from xbrl_lakehouse.integrations.xbrl_filings.schemas import XbrlFilingsDocument
from xbrl_lakehouse.silver.schemas import SilverConfig, SilverStream

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "edgar"
ESEF_FIXTURES = FIXTURES.parent / "esef"
ECB_FIXTURES = FIXTURES.parent / "ecb"
# The validation slice the fixtures were frozen for, not the full universe.
FIXTURE_UNIVERSE = FIXTURES.parent / "universe.toml"
RUN = IngestRun(
    run_id="20261214T142743Z-fixture1",
    started_at=datetime(2026, 12, 14, 14, 27, 43, tzinfo=UTC),
)
# Each downloader run writes one manifest, so ESEF lands in a run of its own, as
# make ingest does.
ESEF_RUN = IngestRun(
    run_id="20261214T143000Z-esef1",
    started_at=datetime(2026, 12, 14, 14, 30, tzinfo=UTC),
)

ECB_RUN = IngestRun(
    run_id="20261214T143500Z-ecb1",
    started_at=datetime(2026, 12, 14, 14, 35, tzinfo=UTC),
)


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if Path(item.path).is_relative_to(Path(__file__).parent):
            item.add_marker(pytest.mark.spark)


def created_table(*, spark: SparkSession, table: TableDefinition) -> StructType:
    """The table as its DDL file creates it, in a scratch schema."""
    spark.sql("CREATE DATABASE IF NOT EXISTS ddl_check")
    name = f"spark_catalog.ddl_check.{table.name}"
    table.create(spark=spark, full_name=name)
    return spark.table(name).schema


def column_types(*, schema: StructType) -> list[tuple[str, str]]:
    return [(f.name, f.dataType.simpleString()) for f in schema.fields]


def silver_config(
    *, spark: SparkSession, tmp_path: Path, stream: SilverStream, bronze: DataFrame
) -> SilverConfig:
    """A Bronze table for the stream with the given rows, in schemas of its own,
    and a config to load it into Silver."""
    name = tmp_path.name.replace("-", "_").lower()
    spark.sql(f"CREATE DATABASE IF NOT EXISTS bronze_{name}")
    spark.sql(f"CREATE DATABASE IF NOT EXISTS silver_{name}")
    config = SilverConfig.model_construct(
        catalog="spark_catalog",
        bronze_schema=f"bronze_{name}",
        silver_schema=f"silver_{name}",
        checkpoint_root=str(tmp_path / "checkpoints"),
        pipeline_version=1,
    )
    bronze.write.saveAsTable(config.bronze_table(stream=stream))
    return config


class FixtureSec:
    """Serves the frozen EDGAR fixtures under their real URLs. A history file that
    was not frozen is a 404, which the downloader records as failed and moves
    past (see unfrozen_history_files)."""

    BASE_URL = "https://data.sec.gov"

    def get_submissions(self, *, cik: int) -> SecDocument:
        name = f"CIK{SecService.format_cik(cik=cik)}.json"
        return self._get(fixture=f"submissions_{name}", path=f"/submissions/{name}")

    def get_submissions_history_file(self, *, name: str) -> SecDocument:
        return self._get(
            fixture=f"submissions_history_{name}", path=f"/submissions/{name}"
        )

    def get_company_facts(self, *, cik: int) -> SecDocument:
        name = f"CIK{SecService.format_cik(cik=cik)}.json"
        return self._get(
            fixture=f"companyfacts_{name}", path=f"/api/xbrl/companyfacts/{name}"
        )

    def get_financial_statements(
        self, *, quarter: str, if_modified_since: str | None = None
    ) -> SecDocument | None:
        """A frozen, trimmed data sets quarter; never "not modified"."""
        return self._get(
            fixture=f"fsds_{quarter}.zip",
            path=f"/files/dera/data/financial-statement-data-sets/{quarter}.zip",
        )

    def _get(self, *, fixture: str, path: str) -> SecDocument:
        file = FIXTURES / fixture
        if not file.exists():
            raise SecNotFoundError(
                message=f"GET {path} returned 404", url=self.BASE_URL + path
            )
        return SecDocument(
            url=self.BASE_URL + path, content=file.read_bytes(), last_modified=None
        )


class FixtureEsef:
    """Serves the frozen ESEF fixtures under their real URLs: the index files
    by year, and each report by the json_url its index entry gives. A year
    without an index fixture, or a report that was not frozen, is a 404. Never
    "not modified"."""

    BASE_URL = "https://filings.xbrl.org"

    def __init__(self) -> None:
        self._reports: dict[str, str] = {}
        for path in ESEF_FIXTURES.glob("index_filings-*.json"):
            for filing in json.loads(path.read_bytes())["data"]:
                attributes = filing["attributes"]
                if attributes.get("json_url"):
                    self._reports[attributes["json_url"]] = attributes["fxo_id"]

    def index_url(self, *, year: int) -> str:
        return f"{self.BASE_URL}/indexes/filings-{year}.json"

    def file_url(self, *, path: str) -> str:
        return f"{self.BASE_URL}{path}"

    def get_index(
        self, *, year: int, if_modified_since: str | None = None
    ) -> XbrlFilingsDocument | None:
        return self._get(
            fixture=f"index_filings-{year}.json", url=self.index_url(year=year)
        )

    def get_file(
        self, *, path: str, if_modified_since: str | None = None
    ) -> XbrlFilingsDocument | None:
        filing_id = self._reports.get(path, "unknown")
        return self._get(
            fixture=f"xbrl_json_{filing_id}.json", url=self.file_url(path=path)
        )

    @staticmethod
    def _get(*, fixture: str, url: str) -> XbrlFilingsDocument:
        file = ESEF_FIXTURES / fixture
        if not file.exists():
            raise XbrlFilingsNotFoundError(message=f"GET {url} returned 404", url=url)
        return XbrlFilingsDocument(
            url=url, content=file.read_bytes(), last_modified=None
        )


class FixtureEcb:
    """Serves the frozen ECB fixtures, one file per year. A year without one
    has no rates."""

    def year_url(self, *, year: int) -> str:
        return f"https://data-api.ecb.europa.eu/service/data/EXR/{year}"

    def get_year(
        self, *, year: int, if_modified_since: str | None = None
    ) -> EcbDocument | None:
        url = self.year_url(year=year)
        file = ECB_FIXTURES / f"exr_{year}.csv"
        if not file.exists():
            raise EcbNoDataError(message=f"GET {url}: no rates", url=url)
        return EcbDocument(url=url, content=file.read_bytes(), last_modified=None)


def unfrozen_history_files() -> list[str]:
    """History files the fixture submissions list but that were not frozen. The
    fixture downloader records each one as a failed download."""
    names: list[str] = []
    for path in sorted(FIXTURES.glob("submissions_CIK*.json")):
        document = SecDocument(
            url=str(path), content=path.read_bytes(), last_modified=None
        )
        names += [
            name
            for name in SecService.submissions_history_files(document=document)
            if not (FIXTURES / f"submissions_history_{name}").exists()
        ]
    return names


class Landing:
    """A landing folder filled by the real downloader from the fixtures."""

    def __init__(self, *, root: Path) -> None:
        self.root = root

    def ingest(self, *, run: IngestRun) -> IngestResult:
        """Every download of the run is stamped with the run's start, not the
        wall clock, so tests can place other runs before or after it."""
        companies = Universe.load(path=FIXTURE_UNIVERSE).edgar_companies
        service = EdgarIngestionService(
            source=FixtureSec(),
            storage=LocalStorage(root=self.root),
            run=run,
            clock=lambda: run.started_at,
        )
        return service.ingest(companies=companies)

    def ingest_esef(self, *, run: IngestRun) -> IngestResult:
        """The ESEF downloader over the ESEF fixtures, stamped like ingest."""
        service = EsefIngestionService(
            source=FixtureEsef(),
            storage=LocalStorage(root=self.root),
            run=run,
            first_year=2020,
            clock=lambda: run.started_at,
        )
        return service.ingest(
            companies=Universe.load(path=FIXTURE_UNIVERSE).esef_companies
        )

    def ingest_ecb(self, *, run: IngestRun) -> IngestResult:
        """The ECB downloader over the ECB fixtures, stamped like ingest."""
        service = EcbIngestionService(
            source=FixtureEcb(),
            storage=LocalStorage(root=self.root),
            run=run,
            first_year=2024,
            clock=lambda: run.started_at,
        )
        return service.ingest()


@pytest.fixture(scope="session")
def spark(tmp_path_factory: pytest.TempPathFactory) -> Iterator[SparkSession]:
    # Matches serverless where it matters: Delta tables by default, ANSI mode on,
    # UTC session time zone. The Delta jars come from Maven on first use.
    builder = (
        SparkSession.builder.master("local[1]")
        .appName("xbrl-lakehouse-tests")
        .config("spark.ui.enabled", "false")
        .config("spark.sql.shuffle.partitions", "1")
        .config("spark.sql.ansi.enabled", "true")
        .config("spark.sql.session.timeZone", "UTC")
        .config("spark.sql.warehouse.dir", str(tmp_path_factory.mktemp("warehouse")))
        .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
        .config(
            "spark.sql.catalog.spark_catalog",
            "org.apache.spark.sql.delta.catalog.DeltaCatalog",
        )
        .config("spark.sql.sources.default", "delta")
        # Delta reads its log with 50 tasks by default. Tiny test tables need one.
        .config("spark.databricks.delta.snapshotPartitions", "1")
        .config("spark.default.parallelism", "1")
    )
    session = configure_spark_with_delta_pip(builder).getOrCreate()
    session.sparkContext.setLogLevel("ERROR")
    yield session
    session.stop()


@pytest.fixture(scope="session")
def landing(tmp_path_factory: pytest.TempPathFactory) -> Landing:
    """One downloader run over every fixture company. Shared and read only: tests
    that add files make their own Landing."""
    landed = Landing(root=tmp_path_factory.mktemp("landing"))
    landed.ingest(run=RUN)
    return landed


@pytest.fixture(scope="session")
def esef_landing(tmp_path_factory: pytest.TempPathFactory) -> Landing:
    """One ESEF downloader run over the ESEF fixtures, in a landing of its own:
    the EDGAR tests count the files of theirs. Shared and read only."""
    landed = Landing(root=tmp_path_factory.mktemp("esef_landing"))
    landed.ingest_esef(run=ESEF_RUN)
    return landed


@pytest.fixture(scope="session")
def ecb_landing(tmp_path_factory: pytest.TempPathFactory) -> Landing:
    """One ECB downloader run over the ECB fixtures, in a landing of its own.
    Shared and read only."""
    landed = Landing(root=tmp_path_factory.mktemp("ecb_landing"))
    landed.ingest_ecb(run=ECB_RUN)
    return landed


def fsds_rows(*, spark: SparkSession, root: Path) -> DataFrame:
    """bronze.edgar_fsds rows for the quarter ZIPs landed under root, as
    FinancialStatementsLoader appends them, for the universe's companies."""
    ciks = {c.cik for c in Universe.load(path=FIXTURE_UNIVERSE).edgar_companies}
    rows = [
        row
        for path in sorted(root.glob("edgar/*/*/fsds_*.zip"))
        for row in FinancialStatementsLoader.rows(path=str(path), ciks=ciks)
    ]
    return spark.createDataFrame(rows, FinancialStatementsLoader.SCHEMA).withColumn(
        "loaded_at", sf.current_timestamp()
    )


def edgar_rows(
    *, spark: SparkSession, root: Path, glob: str = "edgar/*/*/*.json"
) -> DataFrame:
    """Bronze EDGAR rows for the files under root that match glob, as the Bronze
    stream would write them (read in batch, without Auto Loader)."""
    raw = spark.read.format("binaryFile").load(str(root / glob))
    return BronzeLoader.edgar_files(raw=raw)


def esef_rows(
    *, spark: SparkSession, root: Path, glob: str = "esef/*/*/*.json"
) -> DataFrame:
    """Bronze ESEF rows for the files under root that match glob, as the Bronze
    streams would write them."""
    raw = spark.read.format("binaryFile").load(str(root / glob))
    return BronzeLoader.esef_files(raw=raw)


def ecb_rows(*, spark: SparkSession, root: Path) -> DataFrame:
    """Bronze ECB rows for the rates files under root, as the Bronze stream
    would write them."""
    raw = spark.read.format("binaryFile").load(str(root / "ecb/*/*/*.csv"))
    return BronzeLoader.ecb_files(raw=raw)


def manifest_rows(*, spark: SparkSession, root: Path) -> DataFrame:
    """ops.ingest_manifest rows for the manifests under root."""
    raw = spark.read.schema(MANIFEST_SCHEMA).json(
        str(root / LandingLayout.MANIFEST_GLOB)
    )
    return BronzeLoader.manifest(raw=raw)


@pytest.fixture(scope="session")
def bronze_submissions(spark: SparkSession, landing: Landing) -> DataFrame:
    """Bronze rows for the landed submissions and history files."""
    glob = LandingLayout.file_glob(
        source=Source.EDGAR, dataset=EdgarDataset.SUBMISSIONS
    )
    return edgar_rows(spark=spark, root=landing.root, glob=glob).cache()


@pytest.fixture(scope="session")
def bronze_companyfacts(spark: SparkSession, landing: Landing) -> DataFrame:
    """Bronze rows for the landed Company Facts files."""
    glob = LandingLayout.file_glob(
        source=Source.EDGAR, dataset=EdgarDataset.COMPANYFACTS
    )
    return edgar_rows(spark=spark, root=landing.root, glob=glob).cache()
